import { fireEvent, render, screen } from '@testing-library/svelte'
import { afterEach, expect, it, vi } from 'vitest'
import { setLocale } from '../lib/i18n.svelte'
import Settings from './Settings.svelte'

afterEach(() => vi.unstubAllGlobals())

function settings(callback: string, connected = false) {
  return {
    language: null,
    yoto_callback_url: callback,
    sync_cron: '0 12 * * *',
    timezone: 'America/Toronto',
    icon_ai_enabled: false,
    yoto_configured: true,
    yoto_connected: connected,
  }
}

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 })

it('connects directly when Yoto calls back to this Yotube', async () => {
  setLocale('en')
  const callback = `${window.location.origin}/auth/callback`
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json(settings(callback))))
  render(Settings, { params: {} })

  const connect = await screen.findByRole('link', { name: 'Connect to Yoto' })
  expect(connect).not.toHaveAttribute('target')
  expect(screen.queryByLabelText('Address after the Yoto login')).not.toBeInTheDocument()
})

it('finishes the login from a pasted address when the callback is elsewhere', async () => {
  setLocale('en')
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(json(settings('http://localhost:8080/auth/callback')))
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(json(settings('http://localhost:8080/auth/callback', true)))
  vi.stubGlobal('fetch', fetch)
  render(Settings, { params: {} })

  const connect = await screen.findByRole('link', { name: 'Connect to Yoto' })
  expect(connect).toHaveAttribute('target', '_blank')

  const pasted = 'http://localhost:8080/auth/callback?code=c1&state=s1'
  await fireEvent.input(screen.getByLabelText('Address after the Yoto login'), {
    target: { value: pasted },
  })
  await fireEvent.click(screen.getByRole('button', { name: 'Finish connecting' }))

  expect(await screen.findByText('Connected to Yoto!')).toBeInTheDocument()
  const [path, init] = fetch.mock.calls[1]
  expect(path).toBe('/api/auth/complete')
  expect(JSON.parse(init.body)).toEqual({ url: pasted })
})

it('shows why a pasted address was refused', async () => {
  setLocale('en')
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValueOnce(json(settings('http://localhost:8080/auth/callback')))
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: 'No login code', code: 'login_no_code' }), {
          status: 400,
        }),
      ),
  )
  render(Settings, { params: {} })

  await screen.findByRole('link', { name: 'Connect to Yoto' })
  await fireEvent.input(screen.getByLabelText('Address after the Yoto login'), {
    target: { value: 'http://localhost:8080/' },
  })
  await fireEvent.click(screen.getByRole('button', { name: 'Finish connecting' }))
  expect(await screen.findByText(/has no Yoto login code/)).toBeInTheDocument()
})
