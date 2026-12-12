import React from 'react'

export default function LineItems({ items, onChange, dirty }) {
  const update = (index, key, value) => {
    const next = items.map((item, position) => position === index ? { ...item, [key]: value } : item)
    onChange(next)
  }
  const add = () => onChange([...items, { description: '', quantity: 1, unit_price: 0, total: 0, certainty: 1, evidence: 'clerk-added' }])
  const remove = (index) => onChange(items.filter((_, position) => position !== index))

  return (
    <div className="items-wrap">
      <div className="items-head">
        <h3>Line items</h3>
        {dirty.has('line_items') && <span className="edited">edited</span>}
      </div>
      <div className="items-table">
        <div className="items-header">
          <span>Description</span><span>Qty</span><span>Unit price</span><span>Line total</span><span />
        </div>
        {items.map((item, index) => (
          <div className="items-row" key={index}>
            <input value={item.description ?? ''} onChange={(e) => update(index, 'description', e.target.value)} aria-label={`Description ${index + 1}`} />
            <input value={item.quantity ?? ''} onChange={(e) => update(index, 'quantity', e.target.value)} aria-label={`Quantity ${index + 1}`} />
            <input value={item.unit_price ?? ''} onChange={(e) => update(index, 'unit_price', e.target.value)} aria-label={`Unit price ${index + 1}`} />
            <input value={item.total ?? ''} onChange={(e) => update(index, 'total', e.target.value)} aria-label={`Line total ${index + 1}`} />
            <button type="button" className="icon-button" onClick={() => remove(index)} aria-label={`Remove line ${index + 1}`}>✕</button>
            {item.evidence && <div className="items-evidence">Source: “{item.evidence}” · p{item.page || 1}</div>}
          </div>
        ))}
      </div>
      <button type="button" className="secondary" onClick={add}>+ Add line item</button>
    </div>
  )
}
