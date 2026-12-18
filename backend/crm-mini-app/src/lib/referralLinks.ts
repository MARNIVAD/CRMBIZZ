import { apiRequest } from './api'

// Mirrors backend/app/schemas/referral_links.py.
export interface ReferralLinkStats {
  total_clicks: number
  total_clients: number
  conversion_rate: number
}

export interface ReferralLinkOverview {
  business_id: string
  business_name: string
  referral_link: string
  qr_code_svg: string
  stats: ReferralLinkStats
}

export function fetchReferralLink(signal?: AbortSignal): Promise<ReferralLinkOverview> {
  return apiRequest<ReferralLinkOverview>('/referral-links/me', { signal })
}

// Keeps the start of the link and its end, e.g. https://t.me/YourBot?start=b_1234…5678.
export function shortenLink(link: string, head = 24, tail = 8): string {
  if (link.length <= head + tail + 1) return link
  return `${link.slice(0, head)}…${link.slice(-tail)}`
}

// The QR code as a data URI: the SVG is shown through <img>, so it cannot run scripts.
export function svgDataUri(svg: string): string {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
}

// Renders the SVG onto a canvas at the given size and returns a PNG blob.
export function svgToPngBlob(svg: string, size = 1024): Promise<Blob> {
  return new Promise((resolve, reject) => {
    const image = new Image()
    image.onload = () => {
      const canvas = document.createElement('canvas')
      canvas.width = size
      canvas.height = size
      const context = canvas.getContext('2d')
      if (context === null) {
        reject(new Error('canvas'))
        return
      }
      context.fillStyle = '#ffffff'
      context.fillRect(0, 0, size, size)
      context.drawImage(image, 0, 0, size, size)
      canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('png'))), 'image/png')
    }
    image.onerror = () => reject(new Error('svg'))
    image.src = svgDataUri(svg)
  })
}

// Downloads a blob through a temporary link.
export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}
