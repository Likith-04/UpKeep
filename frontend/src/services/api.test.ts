import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, fetchBackendHealth } from './api'

describe('fetchBackendHealth', () => {
  const fetchMock = vi.fn<typeof fetch>()

  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    fetchMock.mockReset()
  })

  it('returns parsed payload on valid 200 response', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({ status: 'healthy', application: 'UPkeep API', version: '0.1.0' }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      ),
    )

    const result = await fetchBackendHealth()
    expect(result).toEqual({
      status: 'healthy',
      application: 'UPkeep API',
      version: '0.1.0',
    })
  })

  it('throws ApiError on non-OK HTTP status', async () => {
    fetchMock.mockResolvedValueOnce(new Response('Server Error', { status: 503 }))

    await expect(fetchBackendHealth()).rejects.toMatchObject({
      name: 'ApiError',
      status: 503,
      message: 'Backend responded with HTTP 503.',
    })
  })

  it('throws ApiError when payload shape is unexpected', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )

    await expect(fetchBackendHealth()).rejects.toThrow(ApiError)
  })
})
