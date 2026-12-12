import React, { useEffect, useState } from 'react'
import { api } from './api.js'
import UploadZone from './components/UploadZone.jsx'
import VerdictBanner from './components/VerdictBanner.jsx'
import InvoicePreview from './components/InvoicePreview.jsx'
import FieldTable from './components/FieldTable.jsx'
import LineItems from './components/LineItems.jsx'
import AuditTrail from './components/AuditTrail.jsx'
import LoadingScreen from './components/LoadingScreen.jsx'

function messageOf(error) {
  if (!error) return ''
  const detail = error.detail
  if (typeof detail === 'string') return detail
  return error.message || 'Request failed'
}

export default function App() {
  const [data, setData] = useState(null)
  const [recent, setRecent] = useState([])
  const [config, setConfig] = useState(null)
  const [clerk, setClerk] = useState(() => localStorage.getItem('invoice-reader-clerk') || '')
  const [busy, setBusy] = useState(false)
  const [checking, setChecking] = useState(false)
  const [checkingName, setCheckingName] = useState('')
  const [error, setError] = useState('')
  const [actionError, setActionError] = useState(null)
  const [dirty, setDirty] = useState(new Set())
  const [note, setNote] = useState('')
  const [overrideReason, setOverrideReason] = useState('')
  const [showHighlights, setShowHighlights] = useState(true)
  const [focusField, setFocusField] = useState(null)

  useEffect(() => {
    api.config().then(setConfig).catch(() => {})
    api.list().then(setRecent).catch(() => {})
  }, [])
  useEffect(() => {
    localStorage.setItem('invoice-reader-clerk', clerk)
  }, [clerk])

  const refreshList = () => api.list().then(setRecent).catch(() => {})

  const load = async (id) => {
    setBusy(true)
    setChecking(true)
    setCheckingName('')
    setError('')
    try {
      const result = await api.get(id)
      setData(result)
      setDirty(new Set())
      setActionError(null)
      setFocusField(null)
      setNote('')
      setOverrideReason('')
    } catch (err) {
      setError(messageOf(err))
    } finally {
      setBusy(false)
      setChecking(false)
    }
  }

  const handleUpload = async (file) => {
    setBusy(true)
    setChecking(true)
    setCheckingName(file?.name || '')
    setError('')
    setActionError(null)
    try {
      const result = await api.upload(file, clerk)
      setData(result)
      setDirty(new Set())
      setNote('')
      setOverrideReason('')
      setFocusField(null)
      refreshList()
    } catch (err) {
      setError(messageOf(err))
    } finally {
      setBusy(false)
      setChecking(false)
    }
  }

  const updateField = (key, value) => {
    setData((prev) => ({
      ...prev,
      extraction: {
        ...prev.extraction,
        fields: {
          ...prev.extraction.fields,
          [key]: { ...(prev.extraction.fields[key] || {}), value },
        },
      },
    }))
    setDirty((prev) => new Set(prev).add(key))
    setActionError(null)
  }

  const updateItems = (items) => {
    setData((prev) => ({
      ...prev,
      extraction: { ...prev.extraction, fields: { ...prev.extraction.fields, line_items: items } },
    }))
    setDirty((prev) => new Set(prev).add('line_items'))
    setActionError(null)
  }

  const patch = () => {
    const result = {}
    dirty.forEach((key) => {
      if (key === 'line_items') result.line_items = data.extraction.fields.line_items
      else result[key] = { value: data.extraction.fields[key]?.value }
    })
    return result
  }

  const saveCorrections = async () => {
    setBusy(true)
    setActionError(null)
    try {
      const result = await api.review(data.id, { actor: clerk || 'clerk', note, fields: patch() })
      setData(result)
      setDirty(new Set())
      setNote('')
      refreshList()
    } catch (err) {
      setActionError({ message: messageOf(err), reasons: err.detail?.reasons || [] })
    } finally {
      setBusy(false)
    }
  }

  const approve = async () => {
    setBusy(true)
    setActionError(null)
    try {
      const force = data.extraction.verdict.decision === 'needs_review' && overrideReason.trim().length > 0
      const result = await api.approve(data.id, {
        actor: clerk || 'clerk',
        note: overrideReason || note,
        fields: patch(),
        force,
      })
      setData(result)
      setDirty(new Set())
      setOverrideReason('')
      refreshList()
    } catch (err) {
      setActionError({ message: messageOf(err), reasons: err.detail?.reasons || [] })
      api.get(data.id).then((fresh) => { setData(fresh); setDirty(new Set()) }).catch(() => {})
    } finally {
      setBusy(false)
    }
  }

  const approved = data?.status === 'approved'
  const needsReview = data?.extraction.verdict.decision === 'needs_review'
  const duplicate = data?.extraction?.validation?.duplicate

  const backToUpload = () => {
    setData(null)
    setError('')
    setActionError(null)
  }

  return (
    <div className="app">
      {checking && <LoadingScreen filename={checkingName} />}
      <header className="site-header">
        <div>
          <button type="button" className="brand" onClick={backToUpload} title="Back to upload" aria-label="Invoice Reader — back to upload">
            IR
          </button>
          <div>
            <h1>Invoice Reader</h1>
            <p>Council accounts · verification before payment</p>
          </div>
        </div>
        <div className="header-right">
          {config && <span className="mode-chip">Extraction: {config.extraction_mode}</span>}
          {config && <span className="mode-chip">OCR: {config.ocr_available ? 'on' : 'off'}</span>}
          {config && <span className="mode-chip">AI: {config.ai_provider}{config.ai_model ? ` · ${config.ai_model}` : ''}</span>}
          {recent.length > 0 && (
            <div className="recent">
              Recent:
              {recent.slice(0, 5).map((item) => (
                <button key={item.id} type="button" onClick={() => load(item.id)} title={`${item.filename} — ${item.verdict}`}>
                  {item.invoice_number || item.id.slice(-6)}
                </button>
              ))}
            </div>
          )}
        </div>
      </header>

      <main>
        {!data ? (
          <UploadZone onUpload={handleUpload} busy={busy} error={error} clerk={clerk} setClerk={setClerk} />
        ) : (
          <>
            <div className="result-top">
              <div>
                <h2>{data.filename}</h2>
                <p className="muted">
                  {data.id} · {data.extraction.ai?.used ? `${data.extraction.extraction_mode} (${data.extraction.ai.model})` : data.extraction.extraction_mode} · {new Date(data.created_at).toLocaleString()}
                </p>
              </div>
              <div className="export-links">
                <a href={api.exportUrl(data.id, 'json')} download>Export JSON</a>
                <a href={api.exportUrl(data.id, 'csv')} download>Export CSV</a>
              </div>
            </div>

            {error && <div className="error-box" role="alert">{error}</div>}
            <VerdictBanner extraction={data.extraction} status={data.status} />

            {duplicate && (
              <div className="duplicate-banner">
                <strong>Duplicate payment risk</strong>
                <span>
                  Possible duplicate of {duplicate.vendor || 'another invoice'}
                  {duplicate.invoice_number ? ` — ${duplicate.invoice_number}` : ''}
                  {typeof duplicate.total === 'number'
                    ? ` — ${duplicate.total.toLocaleString('en-GB', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                    : ''}
                  {' '}(status {duplicate.status || 'unknown'}, seen {duplicate.seen_at})
                </span>
                {duplicate.id && (
                  <button type="button" className="link-button" onClick={() => load(duplicate.id)}>
                    Open invoice
                  </button>
                )}
              </div>
            )}

            <div className="workspace">
              <InvoicePreview
                data={data}
                showHighlights={showHighlights}
                setShowHighlights={setShowHighlights}
                focusField={focusField}
              />
              <div className="review-column">
                <section className="panel">
                  <div className="panel-head">
                    <h3>Extracted fields</h3>
                    <span className="muted">Edit any value you disagree with</span>
                  </div>
                  <FieldTable
                    fields={data.extraction.fields}
                    dirty={dirty}
                    updateField={updateField}
                    focusField={focusField}
                    setFocusField={setFocusField}
                  />
                </section>

                <section className="panel">
                  <LineItems items={data.extraction.fields.line_items || []} onChange={updateItems} dirty={dirty} />
                </section>

                {actionError && (
                  <div className="error-box" role="alert">
                    <strong>{actionError.message}</strong>
                    {actionError.reasons.length > 0 && (
                      <ul>{actionError.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
                    )}
                  </div>
                )}

                {!approved && (
                  <section className="panel actions-panel">
                    <h3>Clerk decision</h3>
                    <label>
                      Note (optional)
                      <textarea value={note} onChange={(e) => setNote(e.target.value)} rows="2" placeholder="What did you check?" />
                    </label>
                    {needsReview && (
                      <label>
                        Override reason — required to approve a flagged invoice
                        <textarea value={overrideReason} onChange={(e) => setOverrideReason(e.target.value)} rows="2" placeholder="e.g. phone-confirmed with vendor; original invoice marked paid in error" />
                      </label>
                    )}
                    <div className="action-buttons">
                      <button className="secondary" type="button" onClick={saveCorrections} disabled={busy || dirty.size === 0}>
                        Save corrections
                      </button>
                      <button className="primary" type="button" onClick={approve} disabled={busy}>
                        {needsReview ? 'Approve with override' : 'Approve invoice'}
                      </button>
                    </div>
                    <p className="muted">Approving adds this invoice to the duplicate register and writes an audit entry.</p>
                  </section>
                )}

                <AuditTrail events={data.audit || []} />
              </div>
            </div>
            <div className="result-footer">
              <button className="secondary" type="button" onClick={backToUpload}>← Upload another</button>
            </div>
          </>
        )}
      </main>
    </div>
  )
}
