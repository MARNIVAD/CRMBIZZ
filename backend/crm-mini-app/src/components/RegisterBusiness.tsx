import { useState, type FormEvent } from 'react'
import { Button, Caption, Card, Input, Section, Title } from '@telegram-apps/telegram-ui'
import { ApiError, errorText } from '../lib/api'
import { createBusiness, normalizePartnerCode, type BusinessCreateBody } from '../lib/business'
import { navigate } from '../lib/router'
import { useOnBlur } from '../lib/touched'

const NAME_MAX = 100
const pad = { padding: '8px 16px' } as const

// Small red hint shown directly under its field.
function FieldError({ text }: { text: string }) {
  return (
    <div role="alert" style={{ color: 'red', fontSize: 12, padding: '4px 16px 0' }}>
      {text}
    </div>
  )
}

// Business registration. The optional partner code (from a reseller) is stored as the business' referrer.
export function RegisterBusiness() {
  const [name, setName] = useState('')
  const [partnerCode, setPartnerCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [partnerNotFound, setPartnerNotFound] = useState(false)
  const [networkError, setNetworkError] = useState<string | null>(null)
  const [retryable, setRetryable] = useState(false)
  const [nameTouched, setNameTouched] = useState(false)
  // The last submitted body: "Повторить" resends the same request, not whatever was typed since.
  const [lastBody, setLastBody] = useState<BusinessCreateBody | null>(null)
  const nameRef = useOnBlur<HTMLInputElement>(() => setNameTouched(true))

  const trimmedName = name.trim()
  const nameEmpty = trimmedName === ''
  const cannotSubmit = nameEmpty || busy

  const send = async (body: BusinessCreateBody) => {
    setBusy(true)
    setLastBody(body)
    setPartnerNotFound(false)
    setNetworkError(null)
    setRetryable(false)
    try {
      await createBusiness(body)
      navigate('/')
    } catch (e) {
      if (e instanceof ApiError && e.status === 400 && e.code === 'invalid_referral_code') {
        setPartnerNotFound(true)
      } else {
        // Only a connection problem or a server error is worth a retry; other errors are shown as they are.
        setNetworkError(errorText(e))
        setRetryable(e instanceof ApiError ? e.status === 0 || e.status >= 500 : false)
      }
    } finally {
      setBusy(false)
    }
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setNameTouched(true)
    if (cannotSubmit) return
    const code = normalizePartnerCode(partnerCode)
    void send(code === '' ? { name: trimmedName } : { name: trimmedName, referral_code: code })
  }

  return (
    <>
      <Title level="2" style={{ padding: '16px 16px 0' }}>
        Регистрация бизнеса
      </Title>
      <form onSubmit={submit}>
        <Section header="Бизнес">
          <Input
            ref={nameRef}
            header="Название бизнеса"
            placeholder="Например: Кофейня на Лиговском"
            maxLength={NAME_MAX}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          {nameTouched && nameEmpty && <FieldError text="Введите название бизнеса" />}
        </Section>

        <Section header="Промокод партнёра (необязательно)">
          <Input
            header="Промокод"
            placeholder="Например: MARNIVAD"
            value={partnerCode}
            onChange={(e) => {
              setPartnerCode(normalizePartnerCode(e.target.value))
              setPartnerNotFound(false)
            }}
            autoCapitalize="characters"
            autoCorrect="off"
          />
          {partnerNotFound && (
            <FieldError text="Промокод не найден, проверьте правильность ввода" />
          )}
        </Section>

        {networkError !== null && (
          <Card style={{ padding: 16, margin: '8px 16px' }}>
            <Caption style={{ color: 'red' }}>Не удалось создать бизнес: {networkError}</Caption>
            {retryable && (
              <div style={{ marginTop: 12 }}>
                <Button size="s" disabled={busy} onClick={() => lastBody !== null && void send(lastBody)}>
                  Повторить
                </Button>
              </div>
            )}
          </Card>
        )}

        <div style={pad}>
          <Button type="submit" stretched disabled={cannotSubmit}>
            {busy ? 'Создание...' : 'Создать бизнес'}
          </Button>
        </div>
      </form>
    </>
  )
}
