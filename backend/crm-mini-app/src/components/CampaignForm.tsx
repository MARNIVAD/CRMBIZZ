import { useState, type FormEvent } from 'react'
import { Button, Caption, Input, List, Section, Select, Textarea, Title } from '@telegram-apps/telegram-ui'
import { apiRequest, errorText, type Campaign, type CampaignCreateBody, type CampaignSendResult } from '../lib/api'
import { navigate } from '../lib/router'
import { useOnBlur } from '../lib/touched'
import {
  DAYS_OPERATORS,
  MAX_DAYS,
  SEGMENT_OPTIONS,
  buildSegmentFilter,
  previewMessage,
  type DaysOperator,
  type SegmentKind,
} from '../lib/segments'

const NAME_MAX = 100
const TEXT_MAX = 4000
const pad = { padding: '8px 16px' } as const

// Small red hint shown directly under its field.
function FieldError({ text }: { text: string }) {
  return (
    <div role="alert" style={{ color: 'red', fontSize: 12, padding: '4px 16px 0' }}>
      {text}
    </div>
  )
}

type Step = 'idle' | 'creating' | 'sending'

export function CampaignForm() {
  const [name, setName] = useState('')
  const [text, setText] = useState('')
  const [kind, setKind] = useState<SegmentKind>('all')
  const [operator, setOperator] = useState<DaysOperator>('>')
  const [days, setDays] = useState('30')
  const [step, setStep] = useState<Step>('idle')
  const [error, setError] = useState<string | null>(null)
  // A field's "required" message appears only after the user touched it (blurred it, or pressed submit).
  const [nameTouched, setNameTouched] = useState(false)
  const [textTouched, setTextTouched] = useState(false)
  const [daysTouched, setDaysTouched] = useState(false)
  const nameRef = useOnBlur<HTMLInputElement>(() => setNameTouched(true))
  const textRef = useOnBlur<HTMLTextAreaElement>(() => setTextTouched(true))
  const daysRef = useOnBlur<HTMLInputElement>(() => setDaysTouched(true))

  const trimmedName = name.trim()
  const trimmedText = text.trim()
  const filter = buildSegmentFilter(kind, operator, days)
  const nameEmpty = trimmedName === ''
  const textEmpty = trimmedText === ''
  const daysInvalid = filter === null
  const busy = step !== 'idle'
  // Disabled (grey, not clickable) while a field is empty, and during the request so nothing is sent twice.
  const cannotSubmit = nameEmpty || textEmpty || daysInvalid || busy

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setNameTouched(true)
    setTextTouched(true)
    if (cannotSubmit || filter === null) return
    setError(null)
    setStep('creating')

    let created: Campaign
    try {
      const body: CampaignCreateBody = { name: trimmedName, message_text: trimmedText, segment_filter: filter }
      created = await apiRequest<Campaign>('/campaigns', { method: 'POST', body })
    } catch (e) {
      setError(`Не удалось создать кампанию: ${errorText(e)}`)
      setStep('idle')
      return
    }

    setStep('sending')
    try {
      await apiRequest<CampaignSendResult>(`/campaigns/${created.id}/send`, { method: 'POST' })
    } catch (e) {
      // The campaign exists as a draft: the list offers "Отправить" for it, so nothing is lost.
      setError(`Кампания «${created.name}» создана как черновик, но отправить не удалось: ${errorText(e)}`)
      setStep('idle')
      return
    }
    navigate('/campaigns')
  }

  return (
    <form onSubmit={submit} noValidate>
      <List>
        <div style={{ padding: '24px 16px 8px' }}>
          <Title level="1" weight="1">
            Новая кампания
          </Title>
        </div>

        <Section header="Основное">
          <Input
            ref={nameRef}
            header="Название"
            placeholder="Например: Вернись к нам"
            value={name}
            maxLength={NAME_MAX}
            disabled={busy}
            status={nameTouched && nameEmpty ? 'error' : 'default'}
            after={nameTouched && nameEmpty ? <FieldError text="Введите название" /> : undefined}
            onChange={(e) => setName(e.target.value)}
          />
          <Textarea
            ref={textRef}
            header="Текст сообщения"
            placeholder="Привет! Покажи код {promo_code} на кассе"
            value={text}
            maxLength={TEXT_MAX}
            disabled={busy}
            status={textTouched && textEmpty ? 'error' : 'default'}
            onChange={(e) => setText(e.target.value)}
          />
          {textTouched && textEmpty && <FieldError text="Введите текст сообщения" />}
        </Section>
        <div style={pad}>
          <Caption>
            Плейсхолдер {'{promo_code}'} заменится личным 4-символьным кодом клиента. Без него код добавится в конец сообщения.
          </Caption>
        </div>

        <Section header="Сегмент">
          <Select header="Кому отправить" value={kind} disabled={busy} onChange={(e) => setKind(e.target.value as SegmentKind)}>
            {SEGMENT_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </Select>
          {kind === 'days' && (
            <>
              <Select header="Дней с последнего визита" value={operator} disabled={busy} onChange={(e) => setOperator(e.target.value as DaysOperator)}>
                {DAYS_OPERATORS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </Select>
              <Input
                header="Количество дней"
                inputMode="numeric"
                value={days}
                disabled={busy}
                ref={daysRef}
                status={daysTouched && daysInvalid ? 'error' : 'default'}
                after={daysTouched && daysInvalid ? <FieldError text={`Целое число от 1 до ${MAX_DAYS}`} /> : undefined}
                onChange={(e) => setDays(e.target.value)}
              />
            </>
          )}
        </Section>

        {trimmedText !== '' && (
          <Section header="Так увидит клиент (код для примера)">
            <div style={{ padding: '12px 16px', whiteSpace: 'pre-wrap' }}>{previewMessage(trimmedText)}</div>
          </Section>
        )}

        {error !== null && (
          <div style={pad}>
            <Caption style={{ color: 'red' }}>{error}</Caption>
          </div>
        )}

        <div style={{ display: 'flex', gap: 12, padding: 16 }}>
          <Button type="button" mode="bezeled" size="l" stretched disabled={busy} onClick={() => navigate('/campaigns')}>
            Отмена
          </Button>
          <Button type="submit" size="l" stretched loading={busy} disabled={cannotSubmit}>
            {step === 'sending' ? 'Отправляем…' : step === 'creating' ? 'Создаём…' : 'Отправить'}
          </Button>
        </div>
      </List>
    </form>
  )
}
