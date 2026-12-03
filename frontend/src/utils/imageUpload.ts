export const IMAGE_TYPES = 'image/jpeg,image/png,image/webp'
const MAX_IMAGE_BYTES = 5 * 1024 * 1024

/** Message when the file cannot be uploaded, or null. The server checks the content again. */
export function imageProblem(file: File): string | null {
  if (!IMAGE_TYPES.split(',').includes(file.type)) return 'Choose a JPEG, PNG or WebP image.'
  if (file.size > MAX_IMAGE_BYTES) return 'The image must be at most 5 MB.'
  return null
}
