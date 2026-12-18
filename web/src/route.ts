// Pages by the URL's hash, so the app stays a set of static files:
// #/ home and sessions, #/search?q=, #/word/银行, #/character/行, #/about,
// #/placement.

import { useEffect, useState } from 'react'

export type Route =
  | { page: 'home' }
  | { page: 'search'; query: string }
  | { page: 'word'; word: string }
  | { page: 'character'; character: string }
  | { page: 'about' }
  | { page: 'placement' }

/** A location hash in ('#/word/%E9%93%B6%E8%A1%8C'); the page it names out. Anything unknown is home. */
export function parseRoute(hash: string): Route {
  const path = hash.replace(/^#\/?/, '')
  const [head, ...rest] = path.split('/')
  const [name, queryString = ''] = head.split('?')
  const value = decodeURIComponent(rest.join('/'))
  if (name === 'search') return { page: 'search', query: new URLSearchParams(queryString).get('q') ?? '' }
  if (name === 'word' && value) return { page: 'word', word: value }
  if (name === 'character' && value) return { page: 'character', character: value }
  if (name === 'about') return { page: 'about' }
  if (name === 'placement') return { page: 'placement' }
  return { page: 'home' }
}

/** A page in; its hash out. */
export function href(route: Route): string {
  switch (route.page) {
    case 'home':
      return '#/'
    case 'search':
      return route.query ? `#/search?q=${encodeURIComponent(route.query)}` : '#/search'
    case 'word':
      return `#/word/${encodeURIComponent(route.word)}`
    case 'character':
      return `#/character/${encodeURIComponent(route.character)}`
    default:
      return `#/${route.page}`
  }
}

export function navigate(route: Route): void {
  window.location.hash = href(route)
}

/** The current page, updated when the hash changes. */
export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parseRoute(window.location.hash))
  useEffect(() => {
    const update = () => setRoute(parseRoute(window.location.hash))
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  return route
}
