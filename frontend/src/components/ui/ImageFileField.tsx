import { IMAGE_TYPES } from '../../utils/imageUpload'

/** File input for one image, named "image". */
export function ImageFileField({ id, label }: { id: string; label: string }) {
  return (
    <div>
      <label htmlFor={id} className="eyebrow">
        {label}
      </label>
      <input
        id={id}
        name="image"
        type="file"
        accept={IMAGE_TYPES}
        aria-describedby={`${id}-hint`}
        className="mt-2 block w-full text-sm file:mr-4 file:cursor-pointer file:border file:border-solid file:border-espresso file:bg-transparent file:px-4 file:py-2 file:text-xs file:font-semibold"
      />
      <p id={`${id}-hint`} className="mt-1.5 text-xs text-espresso-soft">
        JPEG, PNG or WebP, at most 5 MB.
      </p>
    </div>
  )
}
