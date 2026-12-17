import { Button } from '@telegram-apps/telegram-ui'
import type { Campaign } from '../lib/api'
import { formatCreatedAt, statusColor, statusLabel } from '../lib/campaigns'
import { navigate } from '../lib/router'
import { cellStyle } from '../lib/tableStyles'

interface CampaignRowProps {
  campaign: Campaign
  sending: boolean // this campaign's "send" request is in flight
  busy: boolean // any "send" request is in flight (prevents double sends)
  onSend: (campaign: Campaign) => void
}

export function CampaignRow({ campaign, sending, busy, onSend }: CampaignRowProps) {
  return (
    <tr>
      <td style={cellStyle}>{campaign.name}</td>
      <td style={{ ...cellStyle, color: statusColor(campaign.status), fontWeight: 600 }}>{statusLabel(campaign.status)}</td>
      <td style={cellStyle}>{formatCreatedAt(campaign.created_at)}</td>
      <td style={cellStyle}>{campaign.sent_count}</td>
      {/* GET /campaigns carries no redemption data, so there is nothing to show yet. */}
      <td style={{ ...cellStyle, color: 'var(--tgui--hint_color)' }}>—</td>
      <td style={cellStyle}>
        {campaign.status === 'draft' ? (
          <Button size="s" loading={sending} disabled={busy} onClick={() => onSend(campaign)}>
            Отправить
          </Button>
        ) : (
          <Button size="s" mode="bezeled" onClick={() => navigate(`/campaigns/${campaign.id}`)}>
            Просмотр
          </Button>
        )}
      </td>
    </tr>
  )
}
