import { useState } from 'react'
import { Button, Modal, Text, Title } from '@telegram-apps/telegram-ui'
import { isTutorialSeen, markTutorialSeen } from '../lib/tutorial';


// The three steps. Wording follows the product brief; the screens are the real ones in the app.
// There is no "+" button and no "Аналитика" section, so step 2 points at the real "Добавить клиента"
// button and step 3 at the statistics shown on the home screen.
const STEPS = [
  {
    title: '👋 Добро пожаловать в CRM_BIZZ!',
    text: 'Здесь вы управляете клиентами и рассылками.',
    next: 'Далее',
  },
  {
    title: '👥 Добавьте первого клиента',
    text: 'На экране «Клиенты» нажмите «Добавить клиента» или отсканируйте QR-код вашего бизнеса.',
    next: 'Далее',
  },
  {
    title: '📊 Смотрите статистику',
    text: 'На главной вы видите статистику по клиентам и доходам.',
    next: 'Начать работу',
  },
] as const


// Three dots: the current step is filled. Shows "1/3, 2/3, 3/3" progress without numbers in the way.
function ProgressDots({ current, total }: { current: number; total: number }) {
  return (
    <div role="img" aria-label={`Шаг ${current} из ${total}`} style={{ display: 'flex', gap: 8, justifyContent: 'center' }}>
      {Array.from({ length: total }, (_, i) => (
        <span
          key={i}
          style={{
            width: 8,
            height: 8,
            borderRadius: '50%',
            background: i < current ? 'var(--tgui--button_color)' : 'var(--tgui--divider)',
          }}
        />
      ))}
    </div>
  )
}

// Shown on the first start of the Mini App. Closing it by any route (last button, the X, outside tap)
// marks the tutorial as seen, so it does not reappear on the next start.
export function TutorialModal() {
  const [open, setOpen] = useState(() => !isTutorialSeen())
  const [step, setStep] = useState(0)

  const finish = () => {
    markTutorialSeen()
    setOpen(false)
  }

  const isLast = step === STEPS.length - 1
  const current = STEPS[step]

  const next = () => {
    if (isLast) {
      finish()
      return
    }
    setStep((s) => s + 1)
  }

  return (
    <Modal open={open} onOpenChange={(value) => !value && finish()}>
      <div style={{ padding: '24px 20px 20px', display: 'grid', gap: 16, textAlign: 'center' }}>
        <Title level="2" weight="1">
          {current.title}
        </Title>
        <Text>{current.text}</Text>
        <ProgressDots current={step + 1} total={STEPS.length} />
        <Button size="l" stretched onClick={next}>
          {current.next}
        </Button>
      </div>
    </Modal>
  )
}
