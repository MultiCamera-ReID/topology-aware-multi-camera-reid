export type PhotoBox = [number, number, number, number];
type Detection = { width: number; height: number; boxes: PhotoBox[] };

// One instance per open search workspace. Only the selected crop is retained
// by the server. The original File stays available here for manual recropping.
export class SearchPhoto {
  private readonly url: string;
  private session = "";
  private reference = "";
  private pending?: AbortController;
  private original?: File;

  constructor(site: string) {
    this.url = `/v2/sites/${site}/search-photo`;
  }

  headers(): Record<string, string> {
    if (!this.original) return {};
    if (this.pending || !this.reference)
      throw Error("Select one person first.");
    return {
      "X-Photo-Session": this.session,
      "X-Photo-Reference": this.reference,
    };
  }

  private async upload<T>(crop?: PhotoBox | "full"): Promise<T> {
    const file = this.original;
    if (!file) throw Error("Choose a photo first.");
    if (this.pending) throw Error("Photo processing is in progress.");
    const request = new AbortController();
    this.pending = request;
    const headers: Record<string, string> = {
      "Content-Type": file.type,
      "X-Photo-Session": this.session,
    };
    // Send only the extension, never a user's local filename.
    const extension = /\.([a-z0-9]+)$/i.exec(file.name)?.[1];
    if (extension) headers["X-Photo-Filename"] = "photo." + extension;
    if (crop) headers["X-Photo-Crop"] = crop === "full" ? crop : crop.join(",");
    if (this.reference) headers["X-Photo-Reference"] = this.reference;
    try {
      const response = await fetch(this.url + (crop ? "" : "/detect"), {
        method: crop ? "PUT" : "POST",
        headers,
        body: file,
        signal: request.signal,
        cache: "no-store",
      });
      const data = await response.json().catch(() => null);
      request.signal.throwIfAborted();
      if (response.status === 410) this.reference = "";
      if (!response.ok || !data)
        throw Error(data?.detail || "Cannot read the photo.");
      if (crop) this.reference = data.reference;
      return data;
    } finally {
      if (this.pending === request) this.pending = undefined;
    }
  }

  detect(file: File) {
    if (
      !["image/jpeg", "image/png", "image/webp"].includes(file.type) ||
      !file.size ||
      file.size > 8 * 1024 ** 2
    ) {
      throw Error("Choose a JPEG, PNG or WebP photo up to 8 MiB.");
    }
    this.clear();
    this.session = crypto.randomUUID();
    this.original = file;
    return this.upload<Detection>();
  }

  select(crop: PhotoBox | "full") {
    return this.upload<{ width: number; height: number }>(crop);
  }

  clear = () => {
    this.pending?.abort();
    this.pending = undefined;
    if (this.reference) {
      void fetch(this.url + "/clear", {
        method: "POST",
        keepalive: true,
        headers: {
          "X-Photo-Session": this.session,
          "X-Photo-Reference": this.reference,
        },
      }).catch(() => {
        /* The server also expires abandoned references. */
      });
    }
    this.original = undefined;
    this.reference = "";
    this.session = "";
  };
}
