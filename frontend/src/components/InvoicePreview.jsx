import React, { useState } from 'react'
import { api } from '../api.js'

const LABELS = {
  vendor: 'Vendor', supplier_vat: 'VAT no.', invoice_number: 'Invoice no.',
  invoice_date: 'Invoice date', due_date: 'Due date', currency: 'Currency',
  subtotal: 'Subtotal', tax: 'Tax', grand_total: 'Total', po_reference: 'PO',
}

export default function InvoicePreview({ data, showHighlights, setShowHighlights, focusField }) {
  const [page, setPage] = useState(1)
  const extraction = data.extraction
  const highlights = extraction.highlights || []
  const pageCount = extraction.page_count || Math.max(1, ...highlights.map((h) => h.page))
  const visible = highlights.filter(
    (highlight) => highlight.page === page && (!focusField || highlight.field === focusField),
  )

  return (
    <section className="panel preview-panel">
      <div className="panel-head">
        <h3>Source invoice</h3>
        <label className="toggle">
          <input
            type="checkbox"
            checked={showHighlights}
            onChange={(event) => setShowHighlights(event.target.checked)}
          />
          Show where values came from
        </label>
      </div>

      {pageCount > 1 && (
        <div className="page-tabs">
          {Array.from({ length: pageCount }, (_, index) => index + 1).map((number) => (
            <button
              key={number}
              className={number === page ? 'active' : ''}
              onClick={() => setPage(number)}
              type="button"
            >
              Page {number}
            </button>
          ))}
        </div>
      )}

      {focusField && <p className="focus-note">Showing source for: <strong>{LABELS[focusField] || focusField}</strong></p>}

      <div className="page-wrap">
        <img src={api.pageUrl(data.id, page)} alt={`Invoice page ${page}`} className="page-image" />
        {showHighlights && visible.map((box, index) => (
          <div
            key={`${box.field}-${index}`}
            className="highlight-box"
            title={LABELS[box.field] || box.field}
            style={{
              left: `${box.x0 * 100}%`,
              top: `${box.y0 * 100}%`,
              width: `${(box.x1 - box.x0) * 100}%`,
              height: `${(box.y1 - box.y0) * 100}%`,
            }}
          >
            <span>{LABELS[box.field] || box.field}</span>
          </div>
        ))}
      </div>
      <p className="panel-foot">
        {boxesEmpty(extraction) && 'No source regions could be highlighted for this document.'}
      </p>
    </section>
  )
}

function boxesEmpty(extraction) {
  return !(extraction.highlights || []).length
}
