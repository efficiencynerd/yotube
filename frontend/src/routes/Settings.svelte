<script lang="ts">
  import Glyph from '../components/Glyph.svelte'
  import { api } from '../lib/api'
  import { errorMessage } from '../lib/errors'
  import { live } from '../lib/events.svelte'
  import { i18n, LOCALE_NAMES, setLocale, t } from '../lib/i18n.svelte'
  import { setTheme, theme, THEMES } from '../lib/theme.svelte'
  import type { AppSettings, Locale } from '../lib/types'

  const THEME_GLYPHS = { auto: 'monitor', light: 'sun', dark: 'moon' } as const

  let { params }: { params: Record<string, string> } = $props()

  let settings = $state<AppSettings | null>(null)
  let error = $state<string | null>(null)
  // When Yoto's callback is not this Yotube (e.g. localhost while Yotube runs on Home
  // Assistant), the login ends on a page that cannot load: the user pastes its address here.
  let pasted = $state('')
  let completing = $state(false)
  let pasteError = $state<string | null>(null)
  let justConnected = $state(false)

  const manualLogin = $derived(settings !== null && callbackIsElsewhere(settings.yoto_callback_url))

  function callbackIsElsewhere(callback: string): boolean {
    try {
      return new URL(callback).host !== window.location.host
    } catch {
      return false
    }
  }

  async function completeLogin(event: SubmitEvent) {
    event.preventDefault()
    completing = true
    pasteError = null
    try {
      await api.completeLogin(pasted.trim())
      pasted = ''
      justConnected = true
      await load()
    } catch (e) {
      pasteError = errorMessage(e)
    } finally {
      completing = false
    }
  }

  async function load() {
    try {
      settings = await api.getSettings()
      live.authRequired = settings.yoto_configured && !settings.yoto_connected
    } catch (e) {
      error = errorMessage(e)
    }
  }

  async function disconnect() {
    await api.logout().catch((e) => (error = errorMessage(e)))
    await load()
  }

  async function changeLanguage(locale: Locale) {
    setLocale(locale)
    settings = await api.updateSettings({ language: locale }).catch(() => settings)
  }

  $effect(() => {
    load()
  })
</script>

<section class="stack narrow">
  <div class="page-head"><h1>{t('settings.title')}</h1></div>

  {#if params.auth === 'ok' || justConnected}<p class="notice row">
      <Glyph name="check-circle" />
      {t('settings.auth_ok')}
    </p>{/if}
  {#if params.auth === 'error'}<p class="error-box">{t('settings.auth_error')}</p>{/if}
  {#if error}<p class="error-box">{error}</p>{/if}

  {#if settings}
    <div class="panel stack">
      <h2>{t('settings.yoto_title')}</h2>
      {#if !settings.yoto_configured}
        <p class="error-box">{t('settings.not_configured')}</p>
      {:else if settings.yoto_connected}
        <p class="row"><span class="dot ok"></span>{t('settings.connected')}</p>
        <div><button class="btn" onclick={disconnect}>{t('settings.disconnect')}</button></div>
      {:else}
        <p class="row"><span class="dot"></span>{t('settings.disconnected')}</p>
        {#if manualLogin}
          <div>
            <a class="btn btn-primary" href="/api/auth/login" target="_blank" rel="noopener"
              >{t('settings.connect')}</a
            >
          </div>
          <form class="stack paste" onsubmit={completeLogin}>
            <ol class="stack steps">
              <li>{t('settings.paste_step_login')}</li>
              <li>
                {t('settings.paste_step_land')} <code>{settings.yoto_callback_url}</code>
              </li>
              <li>{t('settings.paste_step_copy')}</li>
            </ol>
            <input
              class="input"
              type="url"
              required
              autocomplete="off"
              placeholder={settings.yoto_callback_url + '?code=…'}
              aria-label={t('settings.paste_label')}
              bind:value={pasted}
            />
            {#if pasteError}<p class="error-box">{pasteError}</p>{/if}
            <div>
              <button class="btn btn-primary" type="submit" disabled={completing || !pasted.trim()}
                >{t('settings.paste_submit')}</button
              >
            </div>
          </form>
        {:else}
          <div><a class="btn btn-primary" href="/api/auth/login">{t('settings.connect')}</a></div>
          <p class="muted small">{t('settings.lan_note')}</p>
        {/if}
      {/if}
    </div>

    <div class="panel stack">
      <h2>{t('settings.language')}</h2>
      <div class="row">
        {#each Object.entries(LOCALE_NAMES) as [code, name] (code)}
          <button
            class="btn"
            class:btn-primary={i18n.locale === code}
            onclick={() => changeLanguage(code as Locale)}>{name}</button
          >
        {/each}
      </div>
    </div>

    <div class="panel stack">
      <h2>{t('settings.theme_title')}</h2>
      <div class="row" role="group" aria-label={t('settings.theme_title')}>
        {#each THEMES as value (value)}
          <button
            class="btn"
            class:btn-primary={theme.current === value}
            aria-pressed={theme.current === value}
            onclick={() => setTheme(value)}
            ><Glyph name={THEME_GLYPHS[value]} size={18} /> {t(`settings.theme_${value}`)}</button
          >
        {/each}
      </div>
      <p class="muted small">{t('settings.theme_help')}</p>
    </div>

    <div class="panel stack">
      <h2 class="row"><Glyph name="moon" /> {t('settings.schedule_title')}</h2>
      <p class="muted">
        {t('settings.schedule_text', { cron: settings.sync_cron, timezone: settings.timezone })}
      </p>
    </div>

    <div class="panel stack">
      <h2 class="row"><Glyph name="sparkles" /> {t('settings.icon_ai_title')}</h2>
      <p class="muted">
        {settings.icon_ai_enabled ? t('settings.icon_ai_on') : t('settings.icon_ai_off')}
      </p>
    </div>
  {:else if !error}
    <p class="muted">{t('common.loading')}</p>
  {/if}
</section>

<style>
  .narrow {
    max-width: 720px;
  }
  .dot {
    width: 12px;
    height: 12px;
    border-radius: 50%;
    background: var(--muted);
  }
  .dot.ok {
    background: var(--success);
  }
  .small {
    font-size: 0.85rem;
  }
  .steps {
    margin: 0;
    padding-left: 1.4em;
  }
  .paste code {
    overflow-wrap: anywhere;
  }
</style>
