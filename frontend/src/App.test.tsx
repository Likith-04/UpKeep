import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'

const mockHealthPayload = {
  status: 'healthy' as const,
  application: 'UPkeep API',
  version: '0.1.0',
}

describe('App / Dashboard', () => {
  const fetchMock = vi.fn<typeof fetch>()

  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    fetchMock.mockReset()
  })

  it('renders the dashboard welcome heading and empty workspace notice', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(mockHealthPayload), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )

    render(<App />)

    expect(screen.getByRole('heading', { name: 'Welcome to UPkeep' })).toBeInTheDocument()
    expect(
      screen.getByText('Your dependency workspace is being prepared.'),
    ).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByText('UPkeep API')).toBeInTheDocument()
    })
  })

  it('shows a loading state while checking backend health', async () => {
    let resolveFetch!: (value: Response) => void
    fetchMock.mockReturnValueOnce(
      new Promise<Response>((resolve) => {
        resolveFetch = resolve
      }),
    )

    render(<App />)

    expect(screen.getByRole('status')).toHaveTextContent('Connecting to the FastAPI backend…')
    expect(screen.getByRole('button', { name: 'Retry' })).toBeDisabled()

    resolveFetch(
      new Response(JSON.stringify(mockHealthPayload), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )

    await waitFor(() => {
      expect(screen.getByText('UPkeep API')).toBeInTheDocument()
    })
  })

  it('displays backend details when the health request succeeds', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(mockHealthPayload), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )

    render(<App />)

    await waitFor(() => {
      expect(screen.getByText('UPkeep API')).toBeInTheDocument()
    })

    expect(screen.getByText('healthy')).toBeInTheDocument()
    expect(screen.getByText('0.1.0')).toBeInTheDocument()
    expect(screen.getAllByText('Connected').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('Last Successful Check')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledWith(
      'http://localhost:8000/api/health',
      expect.objectContaining({ method: 'GET' }),
    )
  })

  it('displays a disconnected error state when the backend request fails', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'))

    render(<App />)

    await waitFor(() => {
      expect(screen.getByRole('alert')).toBeInTheDocument()
    })

    expect(screen.getByText('Unable to connect to the backend API')).toBeInTheDocument()
    expect(screen.getAllByText('Disconnected').length).toBeGreaterThanOrEqual(1)
    expect(screen.queryByText('UPkeep API')).not.toBeInTheDocument()
  })

  it('performs a fresh health request when Retry is clicked', async () => {
    fetchMock
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce(
        new Response(JSON.stringify(mockHealthPayload), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      )

    render(<App />)

    await waitFor(() => {
      expect(screen.getByRole('alert')).toBeInTheDocument()
    })

    const retryButton = screen.getByRole('button', { name: 'Retry' })
    expect(retryButton).toBeEnabled()
    fireEvent.click(retryButton)

    await waitFor(() => {
      expect(screen.getByText('UPkeep API')).toBeInTheDocument()
    })

    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})
