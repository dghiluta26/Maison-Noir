import { useState, type FormEvent } from 'react'
import { getAdminCollection, removeCollectionImage, uploadCollectionImage } from '../../services/adminCatalogService'
import type { AdminCollection } from '../../types/adminCatalog'
import { imageProblem } from '../../utils/imageUpload'
import { formFeedback } from '../../utils/productForm'
import { FormAlert } from '../auth/AuthCard'
import { ConfirmDialog } from '../ui/ConfirmDialog'
import { ImageFileField } from '../ui/ImageFileField'

interface CollectionImageProps {
  collection: AdminCollection
  onChange: (image: string | null) => void
}

/** Picture of a collection. Each change is saved at once, separately from the form. */
export function CollectionImage({ collection, onChange }: CollectionImageProps) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [confirming, setConfirming] = useState(false)

  /** Runs one change, then shows the image the server has now. True when it succeeded. */
  async function run(change: () => Promise<unknown>): Promise<boolean> {
    setBusy(true)
    setError('')
    try {
      await change()
      onChange((await getAdminCollection(collection.slug)).image)
      return true
    } catch (err) {
      const feedback = formFeedback<'image'>(err)
      setError(feedback.fields.image ?? feedback.message ?? 'Please try again.')
      return false
    } finally {
      setBusy(false)
    }
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const file = new FormData(form).get('image')
    if (!(file instanceof File) || file.size === 0) {
      setError('Choose an image first.')
      return
    }
    const problem = imageProblem(file)
    if (problem) {
      setError(problem)
      return
    }
    if (await run(() => uploadCollectionImage(collection.slug, file))) form.reset()
  }

  async function handleRemove() {
    await run(() => removeCollectionImage(collection.slug))
    setConfirming(false)
  }

  return (
    <div>
      {error && <FormAlert>{error}</FormAlert>}

      {collection.image ? (
        <>
          <img src={collection.image} alt={`Current picture of ${collection.name}`} className="w-full bg-line" />
          <button
            type="button"
            disabled={busy}
            onClick={() => setConfirming(true)}
            className="mt-2 cursor-pointer text-xs text-burgundy hover:underline"
          >
            Remove image
          </button>
        </>
      ) : (
        <p className="text-sm text-espresso-soft">This collection has no image yet.</p>
      )}

      <form noValidate onSubmit={handleUpload} className="mt-6 space-y-4 border-t border-line pt-6">
        <ImageFileField id="collection-image" label={collection.image ? 'Replace image' : 'New image'} />
        <button type="submit" className="btn-outline w-full" disabled={busy}>
          {busy ? 'Please wait…' : 'Upload image'}
        </button>
      </form>

      {confirming && (
        <ConfirmDialog
          title="Remove this image?"
          confirmLabel="Remove image"
          busy={busy}
          onConfirm={() => void handleRemove()}
          onClose={() => setConfirming(false)}
        >
          The image file is deleted. This cannot be undone.
        </ConfirmDialog>
      )}
    </div>
  )
}
