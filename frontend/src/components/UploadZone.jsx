import React, { useRef, useState } from 'react'

export default function UploadZone({ onUpload, busy, error, clerk, setClerk }) {
  const [dragging, setDragging] = useState(false)
  const inputRef = useRef(null)

  const pick = (file) => {
    if (file) onUpload(file)
  }

  return (
    <section className="upload-card">
      <div className="upload-mark" aria-hidden="true">PDF</div>
      <h1>Read an invoice</h1>
      <p className="lede">
        Upload a PDF or scan. The tool extracts the fields, shows the source for each value,
        and tells you what needs a human look.
      </p>

      <label className="clerk-label" htmlFor="clerk">
        Clerk name
        <input
          id="clerk"
          value={clerk}
          onChange={(event) => setClerk(event.target.value)}
          placeholder="e.g. j.patel"
          autoComplete="off"
        />
      </label>

      <div
        className={`drop-zone ${dragging ? 'dragging' : ''}`}
        onDragOver={(event) => { event.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault()
          setDragging(false)
          pick(event.dataTransfer.files?.[0])
        }}
        onClick={() => inputRef.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(event) => { if (event.key === 'Enter') inputRef.current?.click() }}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff,.bmp,.webp"
          hidden
          onChange={(event) => { pick(event.target.files?.[0]); event.target.value = '' }}
        />
        <strong>{busy ? 'Reading invoice…' : 'Drop an invoice here, or click to browse'}</strong>
        <span>PDF, PNG, JPG, TIFF, BMP or WEBP · up to 10 MB</span>
      </div>

      {error && (
        <div className="error-box" role="alert">
          <strong>Could not process that file.</strong>
          <span>{error}</span>
        </div>
      )}

      <div className="trust-note">
        <span className="dot dot-green" /> Green means all checks passed and every value has a source.
        <span className="dot dot-amber" /> Amber means check it before approving.
      </div>
    </section>
  )
}
