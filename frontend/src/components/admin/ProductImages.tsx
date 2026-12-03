import { useState, type FormEvent } from 'react'
import {
  deleteProductImage,
  getAdminProduct,
  makeImagePrimary,
  uploadProductImage,
} from '../../services/adminCatalogService'
import type { AdminProduct } from '../../types/adminCatalog'
import type { ProductImage } from '../../types/catalog'
import { IMAGE_TYPES, imageProblem } from '../../utils/imageUpload'
import { formFeedback } from '../../utils/productForm'
import { FormAlert } from '../auth/AuthCard'
import { ProductImageFrame } from '../catalog/ProductImageFrame'
import { ConfirmDialog } from '../ui/ConfirmDialog'
import { FormField } from '../ui/FormField'

interface ProductImagesProps {
  product: AdminProduct
  onChange: (images: ProductImage[]) => void
}

/** Images of a product. Each change is saved at once, separately from the form. */
export function ProductImages({ product, onChange }: ProductImagesProps) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [toDelete, setToDelete] = useState<ProductImage | null>(null)

  /** Runs one change, then shows the images the server has now. True when it succeeded. */
  async function run(change: () => Promise<unknown>): Promise<boolean> {
    setBusy(true)
    setError('')
    try {
      await change()
      onChange((await getAdminProduct(product.slug)).images)
      return true
    } catch (err) {
      const feedback = formFeedback<'image' | 'alt_text'>(err)
      setError(feedback.fields.image ?? feedback.fields.alt_text ?? feedback.message ?? 'Please try again.')
      return false
    } finally {
      setBusy(false)
    }
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const file = data.get('image')
    if (!(file instanceof File) || file.size === 0) {
      setError('Choose an image first.')
      return
    }
    const problem = imageProblem(file)
    if (problem) {
      setError(problem)
      return
    }
    const altText = data.get('alt_text')
    const text = typeof altText === 'string' ? altText.trim() : ''
    if (await run(() => uploadProductImage(product.slug, file, text))) form.reset()
  }

  async function handleDelete() {
    if (!toDelete) return
    await run(() => deleteProductImage(product.slug, toDelete.id))
    setToDelete(null)
  }

  return (
    <div>
      {error && <FormAlert>{error}</FormAlert>}

      {product.images.length === 0 ? (
        <p className="text-sm text-espresso-soft">This product has no images yet.</p>
      ) : (
        <ul className="grid grid-cols-2 gap-4">
          {product.images.map((image) => (
            <li key={image.id}>
              <ProductImageFrame image={image} productName={product.name} />
              {image.is_primary ? (
                <p className="mt-2 text-xs font-semibold text-burgundy">Main image</p>
              ) : (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void run(() => makeImagePrimary(product.slug, image.id))}
                  className="mt-2 block cursor-pointer text-xs hover:text-burgundy hover:underline"
                >
                  Make main image
                </button>
              )}
              <button
                type="button"
                disabled={busy}
                onClick={() => setToDelete(image)}
                className="mt-1 block cursor-pointer text-xs text-burgundy hover:underline"
              >
                Delete
              </button>
            </li>
          ))}
        </ul>
      )}

      <form noValidate onSubmit={handleUpload} className="mt-6 space-y-4 border-t border-line pt-6">
        <div>
          <label htmlFor="product-image" className="eyebrow">
            New image
          </label>
          <input
            id="product-image"
            name="image"
            type="file"
            accept={IMAGE_TYPES}
            className="mt-2 block w-full text-sm file:mr-4 file:cursor-pointer file:border file:border-solid file:border-espresso file:bg-transparent file:px-4 file:py-2 file:text-xs file:font-semibold"
          />
          <p className="mt-1.5 text-xs text-espresso-soft">JPEG, PNG or WebP, at most 5 MB.</p>
        </div>
        <FormField
          id="product-alt"
          name="alt_text"
          label="Image description"
          maxLength={200}
          hint="Read aloud to visitors who cannot see the image."
        />
        <button type="submit" className="btn-outline w-full" disabled={busy}>
          {busy ? 'Please wait…' : 'Upload image'}
        </button>
      </form>

      {toDelete && (
        <ConfirmDialog
          title="Delete this image?"
          confirmLabel="Delete image"
          busy={busy}
          onConfirm={() => void handleDelete()}
          onClose={() => setToDelete(null)}
        >
          The image is removed from the store. This cannot be undone.
        </ConfirmDialog>
      )}
    </div>
  )
}
