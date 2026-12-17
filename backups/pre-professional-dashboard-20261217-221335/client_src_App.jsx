import { useEffect, useMemo, useState } from 'react'
import './App.css'

const API_BASE = 'http://127.0.0.1:5000'

const emptyRecord = {
  invoice_number: '',
  invoice_date: '',
  vendor_name: '',
  items: [],
  subtotal: null,
  tax_amount: null,
  total_amount: null,
  needs_review: false,
}

function formatAmount(value) {
  if (value === null || value === undefined || value === '') return '-'
  const number = Number(value)
  return Number.isFinite(number) ? number.toFixed(2) : String(value)
}

function App() {
  const [invoices, setInvoices] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [search, setSearch] = useState('')
  const [file, setFile] = useState(null)
  const [uploadMessage, setUploadMessage] = useState('')
  const [editing, setEditing] = useState(null)
  const [loading, setLoading] = useState(true)

  async function loadInvoices() {
    setLoading(true)
    try {
      const response = await fetch(`${API_BASE}/invoices`)
      if (!response.ok) throw new Error('Could not load invoices')
      const data = await response.json()
      setInvoices(data.invoices || [])
    } catch (error) {
      setUploadMessage(error.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let ignore = false
    async function fetchInitialInvoices() {
      try {
        const response = await fetch(`${API_BASE}/invoices`)
        if (!response.ok) throw new Error('Could not load invoices')
        const data = await response.json()
        if (!ignore) setInvoices(data.invoices || [])
      } catch (error) {
        if (!ignore) setUploadMessage(error.message)
      } finally {
        if (!ignore) setLoading(false)
      }
    }
    fetchInitialInvoices()
    return () => {
      ignore = true
    }
  }, [])

  const filteredInvoices = useMemo(() => {
    const query = search.trim().toLowerCase()
    if (!query) return invoices
    return invoices.filter((invoice) =>
      [invoice.invoice_number, invoice.vendor_name]
        .join(' ')
        .toLowerCase()
        .includes(query),
    )
  }, [invoices, search])

  const selected = invoices.find((invoice) => invoice.id === selectedId) || null
  const processedCount = invoices.filter(
    (invoice) => !invoice.needs_review && invoice.status !== 'Needs Review',
  ).length
  const reviewCount = invoices.filter(
    (invoice) => invoice.needs_review || invoice.status === 'Needs Review',
  ).length

  async function handleUpload(event) {
    event.preventDefault()
    if (!file) {
      setUploadMessage('Select a PDF or image first.')
      return
    }
    const formData = new FormData()
    formData.append('file', file)
    setUploadMessage('Uploading...')
    try {
      const response = await fetch(`${API_BASE}/upload`, {
        method: 'POST',
        body: formData,
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.error || 'Upload failed')
      setUploadMessage(
        `${data.message}. Run the UiPath workflow manually to extract this invoice.`,
      )
      setFile(null)
      event.target.reset()
    } catch (error) {
      setUploadMessage(error.message)
    }
  }

  function openEditor(invoice) {
    setEditing({
      ...emptyRecord,
      ...invoice,
      items: (invoice.items || []).map((item) => ({ ...item })),
    })
  }

  function updateEditingField(field, value) {
    setEditing((current) => ({ ...current, [field]: value }))
  }

  function updateItem(index, field, value) {
    setEditing((current) => {
      const items = current.items.map((item, itemIndex) =>
        itemIndex === index ? { ...item, [field]: value } : item,
      )
      return { ...current, items }
    })
  }

  async function saveCorrections(event) {
    event.preventDefault()
    try {
      const payload = {
        ...editing,
        subtotal: editing.subtotal === '' ? null : editing.subtotal,
        tax_amount: editing.tax_amount === '' ? null : editing.tax_amount,
        total_amount: editing.total_amount === '' ? null : editing.total_amount,
      }
      const response = await fetch(`${API_BASE}/invoices/${editing.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.error || 'Could not save corrections')
      setEditing(null)
      await loadInvoices()
    } catch (error) {
      setUploadMessage(error.message)
    }
  }

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand">Invoice<span>Desk</span></div>
        <nav>
          <button className="nav-active">Dashboard</button>
          <button onClick={() => document.getElementById('upload')?.scrollIntoView()}>
            Upload
          </button>
          <button onClick={() => document.getElementById('history')?.scrollIntoView()}>
            History
          </button>
        </nav>
      </aside>

      <section className="content">
        <header className="page-header">
          <div>
            <p className="eyebrow">Invoice management</p>
            <h1>Dashboard</h1>
          </div>
          <button className="refresh-button" onClick={loadInvoices}>
            Refresh
          </button>
        </header>

        <div className="stats">
          <article><span>Total invoices</span><strong>{invoices.length}</strong></article>
          <article><span>Processed</span><strong>{processedCount}</strong></article>
          <article><span>Needs review</span><strong>{reviewCount}</strong></article>
        </div>

        <section className="upload-card" id="upload">
          <div>
            <p className="eyebrow">New document</p>
            <h2>Upload invoice</h2>
          </div>
          <form onSubmit={handleUpload}>
            <input
              type="file"
              accept=".pdf,.png,.jpg,.jpeg"
              onChange={(event) => setFile(event.target.files[0] || null)}
            />
            <button type="submit">Upload file</button>
          </form>
          {uploadMessage && <p className="upload-message">{uploadMessage}</p>}
        </section>

        <section className="workspace" id="history">
          <div className="history-panel">
            <div className="section-heading">
              <h2>Invoice history</h2>
              <input
                type="search"
                placeholder="Search invoice or vendor"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </div>
            {loading ? (
              <p className="empty">Loading invoices...</p>
            ) : filteredInvoices.length === 0 ? (
              <p className="empty">No invoice records found.</p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr><th>Invoice</th><th>Vendor</th><th>Total</th><th>Status</th></tr>
                  </thead>
                  <tbody>
                    {filteredInvoices.map((invoice) => (
                      <tr
                        key={invoice.id}
                        className={selectedId === invoice.id ? 'selected' : ''}
                        onClick={() => setSelectedId(invoice.id)}
                      >
                        <td>{invoice.invoice_number || '-'}</td>
                        <td>{invoice.vendor_name || '-'}</td>
                        <td>{formatAmount(invoice.total_amount)}</td>
                        <td>
                          <span className={invoice.needs_review ? 'badge review' : 'badge'}>
                            {invoice.status || (invoice.needs_review ? 'Needs Review' : 'Processed')}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <aside className="details-panel">
            {selected ? (
              <>
                <div className="section-heading">
                  <h2>Invoice details</h2>
                  <button className="edit-button" onClick={() => openEditor(selected)}>Edit</button>
                </div>
                <dl>
                  <dt>Invoice number</dt><dd>{selected.invoice_number || '-'}</dd>
                  <dt>Invoice date</dt><dd>{selected.invoice_date || '-'}</dd>
                  <dt>Vendor</dt><dd>{selected.vendor_name || '-'}</dd>
                  <dt>Subtotal</dt><dd>{formatAmount(selected.subtotal)}</dd>
                  <dt>Tax</dt><dd>{formatAmount(selected.tax_amount)}</dd>
                  <dt>Total</dt><dd className="total">{formatAmount(selected.total_amount)}</dd>
                </dl>
                <h3>Items</h3>
                {(selected.items || []).length ? (
                  <div className="items-list">
                    {selected.items.map((item, index) => (
                      <div className="item" key={index}>
                        <span>{item.item_name || '-'}</span>
                        <small>Qty {item.quantity ?? '-'}</small>
                        <strong>{formatAmount(item.amount)}</strong>
                      </div>
                    ))}
                  </div>
                ) : <p className="empty">No item details available.</p>}
              </>
            ) : (
              <div className="empty-details">
                <h2>Invoice details</h2>
                <p>Select an invoice from the history table.</p>
              </div>
            )}
          </aside>
        </section>
      </section>

      {editing && (
        <div className="modal-backdrop" onMouseDown={(event) => {
          if (event.target === event.currentTarget) setEditing(null)
        }}>
          <form className="edit-modal" onSubmit={saveCorrections}>
            <div className="modal-header">
              <h2>Correct invoice</h2>
              <button type="button" onClick={() => setEditing(null)}>Close</button>
            </div>
            <div className="form-grid">
              <label>Invoice number<input value={editing.invoice_number || ''} onChange={(e) => updateEditingField('invoice_number', e.target.value)} /></label>
              <label>Invoice date<input value={editing.invoice_date || ''} onChange={(e) => updateEditingField('invoice_date', e.target.value)} /></label>
              <label>Vendor name<input value={editing.vendor_name || ''} onChange={(e) => updateEditingField('vendor_name', e.target.value)} /></label>
              <label>Subtotal<input type="number" step="0.01" value={editing.subtotal ?? ''} onChange={(e) => updateEditingField('subtotal', e.target.value)} /></label>
              <label>Tax<input type="number" step="0.01" value={editing.tax_amount ?? ''} onChange={(e) => updateEditingField('tax_amount', e.target.value)} /></label>
              <label>Total<input type="number" step="0.01" value={editing.total_amount ?? ''} onChange={(e) => updateEditingField('total_amount', e.target.value)} /></label>
            </div>
            <label className="checkbox">
              <input type="checkbox" checked={Boolean(editing.needs_review)} onChange={(e) => updateEditingField('needs_review', e.target.checked)} />
              Needs review
            </label>
            <h3>Items</h3>
            {editing.items.map((item, index) => (
              <div className="item-editor" key={index}>
                <input placeholder="Description" value={item.item_name || ''} onChange={(e) => updateItem(index, 'item_name', e.target.value)} />
                <input placeholder="Quantity" type="number" value={item.quantity ?? ''} onChange={(e) => updateItem(index, 'quantity', e.target.value)} />
                <input placeholder="Unit price" type="number" step="0.01" value={item.unit_price ?? ''} onChange={(e) => updateItem(index, 'unit_price', e.target.value)} />
                <input placeholder="Amount" type="number" step="0.01" value={item.amount ?? ''} onChange={(e) => updateItem(index, 'amount', e.target.value)} />
              </div>
            ))}
            <button className="save-button" type="submit">Save corrections</button>
          </form>
        </div>
      )}
    </main>
  )
}

export default App
