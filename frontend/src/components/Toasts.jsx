import { X, AlertCircle, CheckCircle2, Info } from 'lucide-react'

const ICONS = {
  error  : <AlertCircle  size={15} color="#dc2626" style={{ flexShrink: 0, marginTop: 1 }} />,
  success: <CheckCircle2 size={15} color="#16a34a" style={{ flexShrink: 0, marginTop: 1 }} />,
  info   : <Info         size={15} color="#2563eb" style={{ flexShrink: 0, marginTop: 1 }} />,
}

export default function Toasts({ toasts, onDismiss }) {
  if (!toasts?.length) return null
  return (
    <div style={{
      position      : 'fixed',
      top           : 60,
      right         : 16,
      zIndex        : 3000,
      display       : 'flex',
      flexDirection : 'column',
      gap           : 8,
      maxWidth      : 400,
    }}>
      {toasts.map(t => (
        <div key={t.id} style={{
          display       : 'flex',
          alignItems    : 'flex-start',
          gap           : 10,
          padding       : '10px 14px',
          background    : 'var(--color-surface, #fff)',
          border        : '1px solid var(--color-border, #cbd5e1)',
          borderRadius  : 10,
          boxShadow     : '0 8px 24px rgba(0,0,0,0.12)',
          animation     : 'slideUp 0.2s ease',
        }}>
          {ICONS[t.type] || ICONS.error}
          <div style={{ flex: 1, fontSize: 13, color: 'var(--color-text, #0f172a)',
                        lineHeight: 1.4 }}>
            {t.msg}
          </div>
          <button onClick={() => onDismiss(t.id)} style={{
            background : 'none', border: 'none', cursor: 'pointer',
            color      : '#94a3b8', padding: 0, lineHeight: 1,
          }}>
            <X size={13} />
          </button>
        </div>
      ))}
      <style>{`@keyframes slideUp{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:translateY(0)}}`}</style>
    </div>
  )
}