import { Button, Modal, Text, Title } from '@telegram-apps/telegram-ui'
import { renewalUrl } from '../lib/subscription'

interface SubscriptionExpiredModalProps {
  open: boolean
  onClose: () => void
}

// Shown when a key action (creating a client, exporting CSV, sending a campaign) is refused because the paid
// subscription has ended. "Продлить" opens the bot, where the owner pays.
export function SubscriptionExpiredModal({ open, onClose }: SubscriptionExpiredModalProps) {
  const url = renewalUrl()

  return (
    <Modal open={open} onOpenChange={(value) => !value && onClose()}>
      <div style={{ padding: '24px 20px 20px', display: 'grid', gap: 16, textAlign: 'center' }}>
        <Title level="2" weight="1">
          Подписка истекла
        </Title>
        <Text>Ваша подписка истекла. Продлите тариф, чтобы продолжить работу.</Text>
        {url !== null ? (
          <Button size="l" stretched onClick={() => window.open(url, '_blank')}>
            Продлить
          </Button>
        ) : (
          <Text>Продление тарифа временно недоступно. Обратитесь к администратору.</Text>
        )}
        <Button size="m" mode="plain" onClick={onClose}>
          Закрыть
        </Button>
      </div>
    </Modal>
  )
}
