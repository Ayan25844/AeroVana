import type { MetadataRoute } from 'next'

export default function manifest(): MetadataRoute.Manifest {
  return {
    id: '/',
    name: 'AeroVana · Visual Task Benchmarking',
    short_name: 'AeroVana',
    description: 'Generate aerial scenes, validate ground truth, and benchmark vision models.',
    start_url: '/',
    scope: '/',
    display: 'standalone',
    background_color: '#fff8df',
    theme_color: '#fff2bd',
    icons: [
      { src: '/pwa-icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
      { src: '/pwa-icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
    ],
  }
}
