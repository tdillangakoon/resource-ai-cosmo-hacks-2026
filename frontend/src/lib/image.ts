const MAX_SIDE = 1600;

/** Resize and re-encode a photo in the browser before upload: phone photos are often over the 5 MB limit, and
 *  re-encoding through a canvas also drops EXIF (including GPS). The server strips it again anyway. */
export async function prepareImage(file: File): Promise<Blob> {
  if (typeof createImageBitmap !== "function") return file;
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext("2d")!.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    const blob = await new Promise<Blob | null>((res) => canvas.toBlob(res, "image/jpeg", 0.85));
    return blob ?? file;
  } catch {
    return file; // let the server decide (it will reject anything that is not an image)
  }
}

export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;
