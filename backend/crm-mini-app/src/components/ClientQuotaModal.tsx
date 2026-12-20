import { Button, Modal, Text, Title } from '@telegram-apps/telegram-ui'
import { navigate } from '../lib/router'
import { renewalUrl } from '../lib/subscription'

interface ClientQuotaModalProps {
  open: boolean
  onClose: () => void
}

// Shown when a new client is refused because the active clients fill the tariff quota. Archiving frees a slot
// (archived clients do not count), and the upgrade button opens the bot, where the owner pays.
export function ClientQuotaModal({ open, onClose }: ClientQuotaModalProps) {
  const url = renewalUrl()

  return (
    <Modal open={open} onOpenChange={(value) => !value && onClose()}>
      <div style={{ padding: '24px 20px 20px', display: 'grid', gap: 16, textAlign: 'center' }}>
        <Title level="2" weight="1">
          Лимит клиентов
        </Title>
        <Text>Вы достигли лимита клиентов. Удалите неактивных или повысьте тариф.</Text>
        <Button
          size="l"
          stretched
          onClick={() => {
            onClose()
            navigate('/clients')
          }}
        >
          Архивировать неактивных
        </Button>
        {url !== null ? (
          <Button size="m" mode="bezeled" stretched onClick={() => window.open(url, '_blank')}>
            Повысить тариф
          </Button>
        ) : (
          <Text>Повышение тарифа временно недоступно. Обратитесь к администратору.</Text>
        )}
        <Button size="m" mode="plain" onClick={onClose}>
          Закрыть
        </Button>
      </div>
    </Modal>
  )
}
