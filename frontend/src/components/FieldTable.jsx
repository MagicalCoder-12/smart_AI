import React from 'react'

const FIELDS = [
  ['vendor', 'Vendor'],
  ['supplier_vat', 'Supplier VAT no.'],
  ['invoice_number', 'Invoice number'],
  ['po_reference', 'PO reference'],
  ['invoice_date', 'Invoice date'],
  ['due_date', 'Due date'],
  ['currency', 'Currency'],
  ['subtotal', 'Subtotal'],
  ['tax', 'Tax / VAT'],
  ['grand_total', 'Grand total'],
]

function level(certainty) {
  if (certainty >= 0.85) return 'high'
  if (certainty >= 0.6) return 'medium'
  return 'low'
}

export default function FieldTable({ fields, dirty, updateField, focusField, setFocusField }) {
  return (
    <div className="field-table">
      {FIELDS.map(([key, label]) => {
        const item = fields[key] || {}
        const value = item.value ?? ''
        return (
          <div className={`field-row ${dirty.has(key) ? 'field-dirty' : ''}`} key={key}>
            <div className="field-label">{label}{dirty.has(key) && <span className="edited">edited</span>}</div>
            <input
              className="field-input"
              value={value}
              placeholder="not found"
              onChange={(event) => updateField(key, event.target.value)}
              aria-label={label}
            />
            <div className="field-meta">
              <span className={`certainty certainty-${level(item.certainty || 0)}`}>
                {item.value == null ? '—' : (item.certainty ?? 0).toFixed(2)}
              </span>
              {item.evidence ? (
                <button
                  type="button"
                  className={`evidence ${focusField === key ? 'evidence-active' : ''}`}
                  title={`Source: ${item.evidence}`}
                  onClick={() => setFocusField(focusField === key ? null : key)}
                >
                  “{item.evidence}” · p{item.page || 1}
                </button>
              ) : (
                <span className="evidence evidence-empty">no source text</span>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}
