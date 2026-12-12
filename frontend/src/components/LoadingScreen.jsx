import React, { useEffect, useState } from 'react'

const STEPS = [
  'Uploading document',
  'Reading text and numbers',
  'Checking totals and dates',
  'Checking for duplicates',
]

export default function LoadingScreen({ filename }) {
  const [step, setStep] = useState(0)

  useEffect(() => {
    if (step >= STEPS.length - 1) return undefined
    const timer = setTimeout(() => setStep((value) => Math.min(value + 1, STEPS.length - 1)), 1800)
    return () => clearTimeout(timer)
  }, [step])

  return (
    <div className="loading-screen" role="status" aria-live="polite">
      <div className="loading-card">
        <div className="loading-spinner" aria-hidden="true" />
        <h2>Checking your invoice…</h2>
        {filename && <p className="loading-file">{filename}</p>}
        <ol className="loading-steps">
          {STEPS.map((label, index) => {
            const state = index < step ? 'done' : index === step ? 'active' : ''
            return (
              <li key={label} className={state}>
                <span className="step-marker" aria-hidden="true">{index < step ? '✓' : ''}</span>
                {label}
              </li>
            )
          })}
        </ol>
        <p className="loading-note">Scanned or multi-page invoices can take a little longer.</p>
      </div>
    </div>
  )
}