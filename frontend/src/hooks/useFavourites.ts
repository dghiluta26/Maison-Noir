import { useContext } from 'react'
import { FavouritesContext, type FavouritesContextValue } from '../context/favouritesContext'

/** The customer's favourites and their actions. Must be used inside <FavouritesProvider>. */
export function useFavourites(): FavouritesContextValue {
  const context = useContext(FavouritesContext)
  if (!context) {
    throw new Error('useFavourites must be used inside <FavouritesProvider>.')
  }
  return context
}
