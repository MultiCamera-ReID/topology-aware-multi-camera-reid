"""Regression tests for browser-storage.ts deletion/prefix recovery under transient failures."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright


def wait_http(url: str, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status < 500:
                    return
        except Exception:
            time.sleep(0.2)
    raise TimeoutError(f"Timed out waiting for {url}")


def run_module_recovery_cases(page, vite_url: str) -> None:
    page.goto(vite_url)
    results = page.evaluate("""async () => {
      const mod = await import("/browser-storage.ts");
      const out = {};

      const origLocalDesc = Object.getOwnPropertyDescriptor(Window.prototype, "localStorage")
        || Object.getOwnPropertyDescriptor(window, "localStorage");
      const origSessionDesc = Object.getOwnPropertyDescriptor(Window.prototype, "sessionStorage")
        || Object.getOwnPropertyDescriptor(window, "sessionStorage");
      const origRemove = Storage.prototype.removeItem;
      const origGet = Storage.prototype.getItem;
      const origSet = Storage.prototype.setItem;
      const origKey = Storage.prototype.key;
      const origLen = Object.getOwnPropertyDescriptor(Storage.prototype, "length");

      function restoreDescriptors() {
        Storage.prototype.removeItem = origRemove;
        Storage.prototype.getItem = origGet;
        Storage.prototype.setItem = origSet;
        Storage.prototype.key = origKey;
        if (origLen) Object.defineProperty(Storage.prototype, "length", origLen);
        if (origLocalDesc) Object.defineProperty(window, "localStorage", origLocalDesc);
        if (origSessionDesc) Object.defineProperty(window, "sessionStorage", origSessionDesc);
      }

      function blockGetter(which) {
        const err = () => new DOMException("Blocked", "SecurityError");
        Object.defineProperty(window, which, { configurable: true, get() { throw err(); } });
      }

      try {
        // Case 1: Codex exact 8-step sequence (failed remove -> unavailable -> clearStoragePrefix -> restore -> read)
        sessionStorage.clear();
        sessionStorage.setItem("personreid-locked:siteA:req1", "old-lock");
        sessionStorage.setItem("personreid-locked:siteB:req1", "siteB-lock");
        sessionStorage.setItem("unrelated-session", "keep-me");
        Storage.prototype.removeItem = function () { throw new DOMException("Denied", "SecurityError"); };
        mod.removeStorage("session", "personreid-locked:siteA:req1");
        out.case1_after_failed_remove = mod.readStorage("session", "personreid-locked:siteA:req1");
        blockGetter("sessionStorage");
        mod.clearStoragePrefix("session", "personreid-locked:siteA:");
        restoreDescriptors();
        out.case1_after_recovery = mod.readStorage("session", "personreid-locked:siteA:req1");
        out.case1_raw_session = sessionStorage.getItem("personreid-locked:siteA:req1");
        out.case1_siteB = mod.readStorage("session", "personreid-locked:siteB:req1");
        out.case1_unrelated = sessionStorage.getItem("unrelated-session");

        // Case 2: Pre-existing un-enumerated keys cleared while unavailable (locked req + map draft) must vanish on recovery
        sessionStorage.clear();
        localStorage.clear();
        sessionStorage.setItem("personreid-locked:siteA:unseen", "stale-unseen");
        sessionStorage.setItem("personreid-map-draft:siteA", JSON.stringify({ base: 1, content: { edges: [], layout: {} }, version: 0 }));
        localStorage.setItem("personreid-map-draft:siteA", JSON.stringify({ base: 1, content: { edges: [], layout: {} }, version: 0 }));
        sessionStorage.setItem("personreid-locked:siteB:keep", "still-here");
        blockGetter("sessionStorage");
        blockGetter("localStorage");
        mod.clearStoragePrefix("session", "personreid-locked:siteA:");
        mod.removeStorage("session", "personreid-map-draft:siteA");
        mod.removeStorage("local", "personreid-map-draft:siteA");
        restoreDescriptors();
        out.case2_unseen_after_recovery = mod.readStorage("session", "personreid-locked:siteA:unseen");
        out.case2_map_session_after_recovery = mod.readStorage("session", "personreid-map-draft:siteA");
        out.case2_map_local_after_recovery = mod.readStorage("local", "personreid-map-draft:siteA");
        out.case2_siteB = mod.readStorage("session", "personreid-locked:siteB:keep");

        // Case 3: New lock written AFTER clear during outage survives subsequent recovery without reverting or wiping
        sessionStorage.clear();
        sessionStorage.setItem("personreid-locked:siteA:req1", "stale-v1");
        sessionStorage.setItem("personreid-locked:siteA:req2", "stale-v2");
        blockGetter("sessionStorage");
        mod.clearStoragePrefix("session", "personreid-locked:siteA:");
        mod.writeStorage("session", "personreid-locked:siteA:req1", "fresh-during-outage");
        out.case3_during_outage = mod.readStorage("session", "personreid-locked:siteA:req1");
        restoreDescriptors();
        out.case3_after_recovery_new = mod.readStorage("session", "personreid-locked:siteA:req1");
        out.case3_after_recovery_req2 = mod.readStorage("session", "personreid-locked:siteA:req2");
        // Explicitly creating another lock after recovery works normally
        mod.writeStorage("session", "personreid-locked:siteA:req1", "created-after-recovery");
        out.case3_post_recovery_write = sessionStorage.getItem("personreid-locked:siteA:req1");

        // Case 4: Failed enumeration (key/length throw), failed reads, and partial recovery
        sessionStorage.clear();
        sessionStorage.setItem("personreid-locked:siteA:enumfail", "stale-enum");
        Object.defineProperty(Storage.prototype, "length", { configurable: true, get() { throw new DOMException("No enum", "SecurityError"); } });
        Storage.prototype.key = function () { throw new DOMException("No enum", "SecurityError"); };
        mod.clearStoragePrefix("session", "personreid-locked:siteA:");
        // Write while enumeration still fails (setItem succeeds on underlying store)
        mod.writeStorage("session", "personreid-locked:siteA:new2", "written-during-enum-fail");
        // Read failure falls back safely
        Storage.prototype.getItem = function () { throw new DOMException("No read", "SecurityError"); };
        out.case4_during_read_fail = mod.readStorage("session", "personreid-locked:siteA:new2");
        restoreDescriptors();
        out.case4_after_recovery_stale = mod.readStorage("session", "personreid-locked:siteA:enumfail");
        out.case4_after_recovery_new2 = mod.readStorage("session", "personreid-locked:siteA:new2");

        // Case 5: Repeated site switches A -> B -> A and remove failure on recovery retry
        sessionStorage.clear();
        sessionStorage.setItem("personreid-locked:siteA:r", "a1");
        sessionStorage.setItem("personreid-locked:siteB:r", "b1");
        blockGetter("sessionStorage");
        mod.clearStoragePrefix("session", "personreid-locked:siteA:");
        mod.clearStoragePrefix("session", "personreid-locked:siteB:");
        restoreDescriptors();
        // removeItem fails on first recovery attempt
        Storage.prototype.removeItem = function () { throw new DOMException("Still blocked", "SecurityError"); };
        out.case5_first_read_a = mod.readStorage("session", "personreid-locked:siteA:r");
        // removeItem succeeds on second recovery attempt
        restoreDescriptors();
        out.case5_second_read_a = mod.readStorage("session", "personreid-locked:siteA:r");
        out.case5_second_read_b = mod.readStorage("session", "personreid-locked:siteB:r");
      } finally {
        restoreDescriptors();
      }
      return out;
    }""")

    print("Module recovery results:", results)
    assert results["case1_after_failed_remove"] is None, results
    assert results["case1_after_recovery"] is None, f"Case 1 resurrected old lock: {results}"
    assert results["case1_raw_session"] is None, f"Case 1 raw sessionStorage not cleaned: {results}"
    assert results["case1_siteB"] == "siteB-lock", results
    assert results["case1_unrelated"] == "keep-me", results

    assert results["case2_unseen_after_recovery"] is None, results
    assert results["case2_map_session_after_recovery"] is None, results
    assert results["case2_map_local_after_recovery"] is None, results
    assert results["case2_siteB"] == "still-here", results

    assert results["case3_during_outage"] == "fresh-during-outage", results
    assert results["case3_after_recovery_new"] == "fresh-during-outage", results
    assert results["case3_after_recovery_req2"] is None, results
    assert results["case3_post_recovery_write"] == "created-after-recovery", results

    assert results["case4_during_read_fail"] == "written-during-enum-fail", results
    assert results["case4_after_recovery_stale"] is None, results
    assert results["case4_after_recovery_new2"] == "written-during-enum-fail", results

    assert results["case5_first_read_a"] is None, results
    assert results["case5_second_read_a"] is None, results
    assert results["case5_second_read_b"] is None, results


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--vite-url", default="")
    args = parser.parse_args()

    proc = None
    vite_url = args.vite_url
    if not vite_url:
        npm = "npm.cmd" if os.name == "nt" else "npm"
        proc = subprocess.Popen(
            [npm, "--prefix", "web", "run", "dev", "--", "--host", "127.0.0.1", "--port", "5179", "--strictPort"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        vite_url = "http://127.0.0.1:5179"
        wait_http(vite_url)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge")
            try:
                page = browser.new_page()
                run_module_recovery_cases(page, vite_url)
            finally:
                browser.close()
    finally:
        if proc is not None:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            else:
                proc.terminate()
                proc.wait(timeout=10)
    print("ALL R11A STORAGE RECOVERY CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
