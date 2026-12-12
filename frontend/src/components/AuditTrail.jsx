import React from 'react'

function stamp(ts) {
  try {
    return new Date(ts).toLocaleString()
  } catch {
    return ts
  }
}

export default function AuditTrail({ events }) {
  return (
    <details className="audit">
      <summary>Audit trail ({events.length})</summary>
      <ol>
        {events.map((event, index) => (
          <li key={index}>
            <time>{stamp(event.ts)}</time>
            <strong>{event.actor}</strong>
            <span className={`audit-action audit-${event.action}`}>{event.action.replaceAll('_', ' ')}</span>
            {event.details && <span className="audit-details">{event.details}</span>}
          </li>
        ))}
      </ol>
    </details>
  )
}
