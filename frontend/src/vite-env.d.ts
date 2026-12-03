/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL of the Django REST API, e.g. http://localhost:8000/api */
  readonly VITE_API_BASE_URL: string
  /** Stripe publishable test key (pk_test_...). */
  readonly VITE_STRIPE_PUBLISHABLE_KEY?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
