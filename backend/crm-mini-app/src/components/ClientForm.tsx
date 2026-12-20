import { useState, type FormEvent } from 'react'
import { Button, Caption, Input, List, Section, Title } from '@telegram-apps/telegram-ui'
import { apiRequest, errorText } from '../lib/api'
import { ClientQuotaModal } from './ClientQuotaModal'
import { SubscriptionExpiredModal } from './SubscriptionExpiredModal'
import { isClientQuotaExceeded, isSubscriptionExpired } from '../lib/subscription'
import { navigate } from '../lib/router'
import { useOnBlur } from '../lib/touched'

const NAME_MAX = 100
const PHONE_MAX = 20
const pad = { padding: '8px 16px' } as const

// Small red hint shown directly under its field.
function FieldError({ text }: { text: string }) {
  return (
    <div role="alert" style={{ color: 'red', fontSize: 12, padding: '4px 16px 0' }}>
      {text}
    </div>
  )
}

// Telephone numbers are sent as typed; the server strips spaces, dashes and brackets and checks the digits.
// Here only the obvious mistakes are caught before the request.
const PHONE_PATTERN = /^[+\d\s\-()]{6,25}$/

// Adds one client by hand. The server assigns the promo code and QR token, and enforces the tariff limit (403).
export function ClientForm() {
  const [firstName, setFirstName] = useState('')
  const [phone, setPhone] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [expired, setExpired] = useState(false)
  const [quotaExceeded, setQuotaExceeded] = useState(false)
  // A field's "required" message appears only after the user touched it (blurred it, or pressed submit).
  const [nameTouched, setNameTouched] = useState(false)
  const [phoneTouched, setPhoneTouched] = useState(false)
  const nameRef = useOnBlur<HTMLInputElement>(() => setNameTouched(true))
  const phoneRef = useOnBlur<HTMLInputElement>(() => setPhoneTouched(true))

  const trimmedName = firstName.trim()
  const trimmedPhone = phone.trim()
  const nameEmpty = trimmedName === ''
  const phoneInvalid = trimmedPhone !== '' && !PHONE_PATTERN.test(trimmedPhone)
  // Disabled (grey, not clickable) while the name is empty or the phone is malformed, and during the request.
  const cannotSubmit = nameEmpty || phoneInvalid || busy

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setNameTouched(true)
    setPhoneTouched(true)
    if (cannotSubmit) return
    setError(null)
    setBusy(true)
    try {
      await apiRequest('/clients', {
        method: 'POST',
        body: { first_name: trimmedName, phone: trimmedPhone === '' ? null : trimmedPhone },
      })
    } catch (e) {
      if (isSubscriptionExpired(e)) setExpired(true)
      else if (isClientQuotaExceeded(e)) setQuotaExceeded(true)
      else setError(`Не удалось добавить клиента: ${errorText(e)}`)
      setBusy(false)
      return
    }
    navigate('/clients')
  }

  return (
    <form onSubmit={submit} noValidate>
      <SubscriptionExpiredModal open={expired} onClose={() => setExpired(false)} />
      <ClientQuotaModal open={quotaExceeded} onClose={() => setQuotaExceeded(false)} />
      <List>
        <div style={{ padding: '24px 16px 8px' }}>
          <Title level="1" weight="1">
            Новый клиент
          </Title>
        </div>

        <Section header="Данные клиента">
          <Input
            ref={nameRef}
            header="Имя"
            placeholder="Например: Анна"
            value={firstName}
            maxLength={NAME_MAX}
            disabled={busy}
            status={nameTouched && nameEmpty ? 'error' : 'default'}
            onChange={(e) => setFirstName(e.target.value)}
          />
          {nameTouched && nameEmpty && <FieldError text="Введите имя клиента" />}
          <Input
            ref={phoneRef}
            header="Телефон (необязательно)"
            placeholder="+7 900 123-45-67"
            inputMode="tel"
            value={phone}
            maxLength={PHONE_MAX}
            disabled={busy}
            status={phoneTouched && phoneInvalid ? 'error' : 'default'}
            onChange={(e) => setPhone(e.target.value)}
          />
          {phoneTouched && phoneInvalid && <FieldError text="Телефон: только цифры, можно начинать с +" />}
        </Section>

        {error !== null && (
          <div style={pad}>
            <Caption style={{ color: 'red' }}>{error}</Caption>
          </div>
        )}

        <div style={{ display: 'flex', gap: 12, padding: 16 }}>
          <Button type="button" mode="bezeled" size="l" stretched disabled={busy} onClick={() => navigate('/clients')}>
            Отмена
          </Button>
          <Button type="submit" size="l" stretched loading={busy} disabled={cannotSubmit}>
            {busy ? 'Сохраняем…' : 'Добавить'}
          </Button>
        </div>
      </List>
    </form>
  )
}
