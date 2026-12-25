"""One-shot Linux renderer. Only a bounded PNG leaves the child."""

import io
import math
import os
import sys


def isolate():
    """Disallow network and process creation before decoding untrusted input."""
    import ctypes as c
    import errno

    lib = c.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype = c.c_void_p
    ctx = c.c_void_p(lib.seccomp_init(0x7FFF0000))  # SCMP_ACT_ALLOW
    if not ctx:
        raise RuntimeError
    for call in (
        b"socket",
        b"connect",
        b"execve",
        b"execveat",
        b"fork",
        b"vfork",
        b"clone",
        b"clone3",
    ):
        number = lib.seccomp_syscall_resolve_name(call)
        if number >= 0 and lib.seccomp_rule_add(ctx, 0x50000 | errno.EPERM, number, 0):
            raise RuntimeError
    if lib.seccomp_load(ctx):
        raise RuntimeError
    lib.seccomp_release(ctx)


def render(raw):
    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = 16000000
    if raw.startswith(b"%PDF-"):
        import pypdfium2 as pdf

        doc = pdf.PdfDocument(raw)
        page = doc[0]
        w, h = page.get_size()
        if not 1 <= min(w, h) <= max(w, h) <= 50000:
            raise ValueError
        image = page.render(scale=1600 / max(w, h)).to_pil()
    else:
        if raw.lstrip().startswith(b"<"):
            import resvg_py
            from defusedxml import ElementTree

            root = ElementTree.fromstring(raw, forbid_dtd=True)
            if root.tag.split("}")[-1] != "svg":
                raise ValueError
            for i, node in enumerate(root.iter()):
                if i > 12000 or node.tag.split("}")[-1] not in {
                    "svg",
                    "g",
                    "path",
                    "rect",
                    "circle",
                    "ellipse",
                    "line",
                    "polyline",
                    "polygon",
                    "text",
                    "tspan",
                    "title",
                    "desc",
                    "defs",
                    "clipPath",
                }:
                    raise ValueError
                for k, v in node.attrib.items():
                    if k.split("}")[-1].lower().startswith(
                        ("on", "href", "base")
                    ) or any(
                        x in v.lower()
                        for x in ("url", "@", "file:", "data:", "://", "\\")
                    ):
                        raise ValueError
            raw = resvg_py.svg_to_bytes(
                svg_string=ElementTree.tostring(root, encoding="unicode"), width=1600
            )
        image = Image.open(io.BytesIO(raw), formats=("PNG", "JPEG"))
    if math.prod(image.size) > 16000000 or max(image.size) > 16000:
        raise ValueError
    image = ImageOps.exif_transpose(image)
    image.thumbnail((1600, 1600))
    clean = Image.new("RGB", image.size, "white")
    rgba = image.convert("RGBA")
    clean.paste(rgba, mask=rgba.getchannel("A"))
    clean.save(sys.stdout.buffer, format="PNG")


if __name__ == "__main__":
    import resource

    for limit, value in [
        (resource.RLIMIT_AS, 512 << 20),
        (resource.RLIMIT_CPU, 5),
        (resource.RLIMIT_FSIZE, 0),
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_NOFILE, 48),
    ]:
        resource.setrlimit(limit, (value, value))
    if os.getuid() == 0:
        os.setgroups([])
        os.setgid(65534)
        os.setuid(65534)
    isolate()
    render(sys.stdin.buffer.read(6 * 1024 * 1024 + 1))
