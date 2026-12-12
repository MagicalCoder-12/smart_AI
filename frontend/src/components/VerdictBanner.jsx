import React from 'react'

const CHECKS = [
  ['line_items_sum_matches_subtotal', 'Line items = subtotal'],
  ['line_totals_match_qty_x_price', 'Each line qty × price = total'],
  ['subtotal_plus_tax_equals_total', 'Subtotal + tax = total'],
  ['dates_valid_and_ordered', 'Dates valid and ordered'],
  ['required_fields_present', 'Required fields present'],
  ['all_values_have_evidence', 'Every value has source text'],
]

function CheckRow({ checks }) {
  return (
    <div className="check-row">
      {CHECKS.map(([key, label]) => (
        <span className={`check ${checks[key] ? 'check-pass' : 'check-fail'}`} key={key}>
          {checks[key] ? '✓' : '✕'} {label}
        </span>
      ))}
      <span className={`check ${checks.duplicate ? 'check-fail' : 'check-pass'}`}>
                {checks.duplicate ? '✕ Duplicate found — review' : '✓ No duplicate match'}
              </span>
      {checks.high_value && <span className="check check-fail">✕ High value — second person</span>}
    </div>
  )
}

export default function VerdictBanner({ extraction, status }) {
  const decision = extraction.verdict?.decision
  const reasons = extraction.verdict?.reasons || []
  const warnings = extraction.verdict?.warnings || []
  const checks = extraction.validation || {}
  const safe = decision === 'safe_to_approve'
  const approved = status === 'approved'

  if (approved) {
    return (
      <section className="verdict verdict-approved">
        <div className="verdict-head">
          <span className="verdict-icon">✓</span>
          <div>
            <h2>Approved</h2>
            <p>This invoice was approved. The checks and notes below are kept for audit.</p>
          </div>
          <span className="approved-stamp">APPROVED</span>
        </div>
        {reasons.length > 0 && (
          <details className="history-notes">
            <summary>Flags recorded when it was processed ({reasons.length})</summary>
            <ul>{reasons.map((reason, index) => <li key={index}>{reason}</li>)}</ul>
          </details>
        )}
        <CheckRow checks={checks} />
      </section>
    )
  }

  return (
    <section className={`verdict ${safe ? 'verdict-safe' : 'verdict-review'}`}>
      <div className="verdict-head">
        <span className="verdict-icon">{safe ? '✓' : '!'}</span>
        <div>
          <h2>{safe ? 'Safe to approve' : 'Needs review'}</h2>
          <p>
            {safe
              ? 'All automated checks passed. Confirm the highlighted values against the invoice before approving.'
              : 'Do not approve without checking the points below against the source document.'}
          </p>
        </div>
        {status === 'approved' && <span className="approved-stamp">APPROVED</span>}
      </div>

      {reasons.length > 0 && (
        <ul className="reason-list">
          {reasons.map((reason, index) => <li key={index}>{reason}</li>)}
        </ul>
      )}

      {safe && warnings.length > 0 && (
        <div className="warning-note">
          <strong>AI provider unavailable — local extraction used.</strong>
          <ul>{warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul>
          <span>All deterministic checks passed; review the highlighted values before approving.</span>
        </div>
      )}

      <CheckRow checks={checks} />

      <p className="verdict-foot">
        Certainty is an extraction signal, not a model self-confidence score. A value marked green
        can still be wrong — the source text and page highlight are there so you can verify it quickly.
      </p>
    </section>
  )
}
