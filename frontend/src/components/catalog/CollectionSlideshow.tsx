import { useEffect, useState, type FocusEvent, type PointerEvent, type ReactNode } from 'react'
import { Link } from 'react-router'
import type { CollectionListItem } from '../../types/catalog'

const SLIDE_MS = 6000

/**
 * Pictures of the collections, with the layout of a collection page. It changes by
 * itself, but waits while it is hovered or focused with the keyboard, and starts
 * paused when the visitor prefers reduced motion.
 *
 * --hero: height of the hero; --picture: width of the picture; --fade: length of the faded edge.
 */
export function CollectionSlideshow({ collections }: { collections: CollectionListItem[] }) {
  const [current, setCurrent] = useState(0)
  const [paused, setPaused] = useState(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches)
  const [hovered, setHovered] = useState(false)
  const [focused, setFocused] = useState(false)
  const count = collections.length
  const running = count > 1 && !paused && !hovered && !focused

  useEffect(() => {
    if (!running) return
    const timer = window.setTimeout(() => setCurrent((index) => (index + 1) % count), SLIDE_MS)
    return () => window.clearTimeout(timer)
  }, [running, current, count])

  function move(step: number) {
    setCurrent((index) => (index + step + count) % count)
  }

  function handlePause() {
    setPaused(!paused)
    // Play works at once, although the button still has the focus.
    setFocused(false)
  }

  function handlePointerEnter(event: PointerEvent) {
    if (event.pointerType === 'mouse') setHovered(true)
  }

  function handleFocus(event: FocusEvent) {
    if (event.target.matches(':focus-visible')) setFocused(true)
  }

  function handleBlur(event: FocusEvent) {
    if (!event.currentTarget.contains(event.relatedTarget)) setFocused(false)
  }

  if (count === 0) return null

  return (
    <section
      aria-roledescription="carousel"
      aria-label="The collections in pictures"
      onPointerEnter={handlePointerEnter}
      onPointerLeave={() => setHovered(false)}
      onFocus={handleFocus}
      onBlur={handleBlur}
      className="relative overflow-hidden border-b-3 border-champagne bg-burgundy lg:min-h-(--hero) lg:[--hero:max(50dvh,24rem)] lg:[--picture:min(calc(var(--hero)*2),64vw)]"
    >
      <div className="relative aspect-video w-full lg:absolute lg:inset-y-0 lg:left-0 lg:aspect-auto lg:h-full lg:w-(--picture)">
        {collections.map((collection, index) => (
          <img
            key={collection.id}
            src={collection.image ?? undefined}
            alt=""
            fetchPriority={index === 0 ? 'high' : 'low'}
            className={`absolute inset-0 h-full w-full object-cover object-left transition-opacity duration-1000 motion-reduce:transition-none ${
              index === current ? 'opacity-100' : 'opacity-0'
            }`}
          />
        ))}
      </div>

      <div className="burgundy-fade relative -mt-24 px-4 pt-32 pb-8 [--fade-direction:to_bottom] [--fade:6rem] motion-safe:animate-slide-in-right sm:-mt-32 sm:px-6 sm:pt-40 sm:[--fade:8rem] lg:mt-0 lg:ml-[calc(var(--picture)*0.6)] lg:flex lg:min-h-(--hero) lg:items-center lg:py-10 lg:pr-12 lg:pl-[calc(var(--picture)*0.4)] lg:[--fade-direction:to_right] lg:[--fade:calc(var(--picture)*0.39)]">
        <div className="w-full max-w-lg min-w-0">
          {/* All in the same place, so the height does not change. */}
          <div aria-live={running ? 'off' : 'polite'} className="grid">
            {collections.map((collection, index) => (
              <Slide
                key={collection.id}
                collection={collection}
                label={`${index + 1} of ${count}`}
                active={index === current}
              />
            ))}
          </div>
          {count > 1 && (
            <div className="mt-6 -ml-3 flex items-center">
              <Control label="Previous collection" onClick={() => move(-1)}>
                <path d="M15 5l-7 7 7 7" />
              </Control>
              <span className="min-w-14 text-center text-sm text-taupe">
                {current + 1} / {count}
              </span>
              <Control label="Next collection" onClick={() => move(1)}>
                <path d="M9 5l7 7-7 7" />
              </Control>
              <Control label={paused ? 'Play the slideshow' : 'Pause the slideshow'} onClick={handlePause}>
                {paused ? <path d="M8 5.5v13l10-6.5z" /> : <path d="M9 6v12M15 6v12" />}
              </Control>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}

function Slide({ collection, label, active }: { collection: CollectionListItem; label: string; active: boolean }) {
  return (
    <div
      role="group"
      aria-roledescription="slide"
      aria-label={label}
      inert={!active}
      className={`col-start-1 row-start-1 self-end transition-opacity duration-700 motion-reduce:transition-none lg:self-center ${
        active ? 'opacity-100' : 'opacity-0'
      }`}
    >
      <h2 className="text-[2rem] leading-[1.08] break-words text-ivory sm:text-5xl xl:text-6xl">{collection.name}</h2>
      {collection.tagline && (
        <p lang="fr" className="mt-3 font-serif text-2xl text-champagne italic">
          {collection.tagline}
        </p>
      )}
      <Link
        to={`/collections/${collection.slug}`}
        aria-label={`Discover ${collection.name}`}
        className="btn mt-6 bg-ivory text-espresso hover:bg-champagne"
      >
        Discover the collection
      </Link>
    </div>
  )
}

function Control({ label, onClick, children }: { label: string; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      className="inline-flex size-11 cursor-pointer items-center justify-center text-ivory transition-colors hover:text-champagne focus-visible:outline-champagne"
    >
      <svg
        aria-hidden="true"
        viewBox="0 0 24 24"
        className="size-6"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        {children}
      </svg>
    </button>
  )
}
