import { useEffect, useMemo, useState } from 'react'
import './App.css'

const configuredApiBase = (import.meta.env.VITE_API_BASE_URL
  || (import.meta.env.PROD
    ? 'https://invoice-extraction-backend-ak7x.onrender.com/api'
    : 'http://127.0.0.1:5000/api')).replace(/\/+$/, '')
const API_BASE = /\/api$/i.test(configuredApiBase) ? configuredApiBase : `${configuredApiBase}/api`
const PAGE_SIZE = 8
const REPORT_MONTHS = (() => {
  const now = new Date()
  return Array.from({ length: 6 }, (_, index) => {
    const date = new Date(now.getFullYear(), now.getMonth() - 5 + index, 1)
    return {
      label: date.toLocaleDateString('en', { month: 'short' }),
      key: `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`,
    }
  })
})()
const NAV_ITEMS = [
  { id: 'dashboard', label: 'Dashboard', icon: 'grid' },
  { id: 'upload', label: 'Upload invoice', icon: 'upload' },
  { id: 'invoices', label: 'All invoices', icon: 'file' },
  { id: 'review', label: 'Review required', icon: 'alert' },
  { id: 'reports', label: 'Reports & analytics', icon: 'chart' },
  { id: 'settings', label: 'Settings / About', icon: 'settings' },
]

function Icon({ name, size = 18 }) {
  const paths = {
    grid: <><rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" /><rect x="3" y="14" width="7" height="7" rx="1" /><rect x="14" y="14" width="7" height="7" rx="1" /></>,
    upload: <><path d="M12 16V4" /><path d="m7 9 5-5 5 5" /><path d="M4 20h16" /></>,
    file: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><path d="M14 2v6h6M8 13h8M8 17h8" /></>,
    alert: <><path d="m10.3 3.9-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.7-3.1l-8-14a2 2 0 0 0-3.4 0Z" /><path d="M12 9v4m0 4h.01" /></>,
    chart: <><path d="M3 3v18h18" /><path d="m19 9-5 5-4-4-5 5" /></>,
    settings: <><circle cx="12" cy="12" r="3" /><path d="m19.4 15 .1.1 1.4 1.1-1.4 2.4-1.7-.7a8 8 0 0 1-1.5.9l-.3 1.8h-2.8l-.3-1.8a8 8 0 0 1-1.5-.9l-1.7.7-1.4-2.4 1.4-1.1a7 7 0 0 1 0-1.8l-1.4-1.1 1.4-2.4 1.7.7a8 8 0 0 1 1.5-.9l.3-1.8h2.8l.3 1.8a8 8 0 0 1 1.5.9l1.7-.7 1.4 2.4-1.4 1.1a7 7 0 0 1 0 1.7Z" /></>,
    search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></>,
    refresh: <><path d="M20 7v5h-5M4 17v-5h5" /><path d="M5.5 9A7 7 0 0 1 18 6l2 2M4 16l2 2a7 7 0 0 0 12.5-3" /></>,
    download: <><path d="M12 3v12m-5-5 5 5 5-5" /><path d="M5 21h14" /></>,
    close: <><path d="m18 6-12 12M6 6l12 12" /></>,
    chevron: <path d="m9 18 6-6-6-6" />,
    clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
    check: <path d="m5 12 4 4L19 6" />,
    arrow: <><path d="M7 17 17 7M7 7h10v10" /></>,
  }
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {paths[name] || paths.file}
    </svg>
  )
}

function invoiceDate(value) {
  if (!value) return null
  const input = String(value).trim()
  const iso = input.match(/^(\d{4})-(\d{1,2})-(\d{1,2})/)
  if (iso) return new Date(Number(iso[1]), Number(iso[2]) - 1, Number(iso[3]))
  const dmy = input.match(/^(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})$/)
  if (dmy) {
    const year = Number(dmy[3]) < 100 ? 2000 + Number(dmy[3]) : Number(dmy[3])
    return new Date(year, Number(dmy[2]) - 1, Number(dmy[1]))
  }
  const parsed = new Date(input)
  return Number.isNaN(parsed.getTime()) ? null : parsed
}

function money(value, currency = 'INR') {
  const amount = Number(value)
  if (value === null || value === undefined || value === '' || !Number.isFinite(amount)) return '—'
  if (!/^[A-Z]{3}$/.test(currency || '')) {
    return new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(amount)
  }
  try {
    return new Intl.NumberFormat('en-IN', { style: 'currency', currency, maximumFractionDigits: 2 }).format(amount)
  } catch {
    return `${currency} ${new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(amount)}`
  }
}

function statusOf(invoice) {
  return invoice.needs_review || invoice.status === 'Needs Review' ? 'Needs Review' : invoice.status || 'Processed'
}

function jobStatusLabel(status) {
  return ['Uploading', 'Processing', 'Processed', 'Needs Review', 'Failed'].includes(status)
    ? status
    : 'Failed'
}

function apiFileUrl(path) {
  return path ? `${API_BASE.replace(/\/api$/, '')}${path}` : ''
}

async function fetchAllInvoices() {
  const invoices = []
  let page = 1
  let pages = 1
  do {
    const response = await fetch(`${API_BASE}/invoices?page=${page}&page_size=500`)
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Could not load invoices')
    invoices.push(...(Array.isArray(data.invoices) ? data.invoices : []))
    pages = Number(data.pages) || 1
    page += 1
  } while (page <= pages)
  return invoices
}

function App() {
  const [invoices, setInvoices] = useState([])
  const [activePage, setActivePage] = useState('dashboard')
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('All statuses')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [sortBy, setSortBy] = useState('date-newest')
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState(null)
  const [editing, setEditing] = useState(null)
  const [files, setFiles] = useState([])
  const [dragging, setDragging] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [uploadBusy, setUploadBusy] = useState(false)
  const [jobs, setJobs] = useState([])
  const [notice, setNotice] = useState(null)
  const [saving, setSaving] = useState(false)

  async function loadInvoices(showLoading = true) {
    if (showLoading) setLoading(true)
    try {
      setInvoices(await fetchAllInvoices())
    } catch (error) {
      setNotice({ type: 'error', text: `${error.message}. Check that Flask is running at ${API_BASE}.` })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let ignore = false
    async function fetchInitialInvoices() {
      try {
        const records = await fetchAllInvoices()
        if (!ignore) setInvoices(records)
      } catch (error) {
        if (!ignore) {
          setNotice({ type: 'error', text: `${error.message}. Check that Flask is running at ${API_BASE}.` })
        }
      } finally {
        if (!ignore) setLoading(false)
      }
    }
    fetchInitialInvoices()
    fetch(`${API_BASE}/processing?limit=20`)
      .then(async (response) => {
        const data = await response.json()
        if (!response.ok) throw new Error(data.error || 'Could not load processing jobs')
        if (!ignore) setJobs(Array.isArray(data.jobs) ? data.jobs : [])
      })
      .catch((error) => {
        if (!ignore) setNotice({ type: 'warning', text: error.message })
      })
    return () => { ignore = true }
  }, [])

  useEffect(() => {
    const activeStatuses = new Set(['Processing'])
    if (!jobs.some((job) => activeStatuses.has(job.status))) return undefined
    const timer = window.setInterval(async () => {
      const pending = jobs.filter((job) => activeStatuses.has(job.status))
      for (const job of pending) {
        try {
          const response = await fetch(`${API_BASE}/processing/${job.job_id}`)
          if (!response.ok) continue
          const update = await response.json()
          if (update.status !== job.status) {
            setJobs((current) => current.map((item) => item.job_id === update.job_id ? update : item))
            if (update.invoice) {
              await loadInvoices(false)
              setNotice({
                type: update.status === 'Needs Review' ? 'warning' : 'success',
                text: update.message,
              })
            }
          }
        } catch {
          setNotice((current) => current?.text === 'Could not refresh processing status. Flask may be temporarily unavailable.'
            ? current
            : { type: 'warning', text: 'Could not refresh processing status. Flask may be temporarily unavailable.' })
        }
      }
    }, 2500)
    return () => window.clearInterval(timer)
  }, [jobs])

  const reviewInvoices = useMemo(
    () => invoices.filter((invoice) => statusOf(invoice) === 'Needs Review'),
    [invoices],
  )
  const processedInvoices = invoices.filter((invoice) => statusOf(invoice) === 'Processed')
  const failedJobs = jobs.filter((job) => job.status === 'Failed').length
  const totalAmount = invoices.reduce((sum, invoice) => sum + (Number(invoice.total_amount) || 0), 0)
  const nav = NAV_ITEMS.find((item) => item.id === activePage) || NAV_ITEMS[0]

  const filteredInvoices = useMemo(() => {
    const query = search.trim().toLowerCase()
    const results = invoices.filter((invoice) => {
      const matchesSearch = !query || [
        invoice.invoice_number,
        invoice.vendor_name,
        invoice.customer_name,
      ].some((value) => String(value || '').toLowerCase().includes(query))
      const status = statusOf(invoice)
      const matchesStatus = statusFilter === 'All statuses' || status === statusFilter
      const date = invoiceDate(invoice.invoice_date)
      const matchesFrom = !dateFrom || (date && date >= new Date(`${dateFrom}T00:00:00`))
      const matchesTo = !dateTo || (date && date <= new Date(`${dateTo}T23:59:59`))
      return matchesSearch && matchesStatus && matchesFrom && matchesTo
    })
    return results.sort((left, right) => {
      if (sortBy === 'total-high') return (Number(right.total_amount) || 0) - (Number(left.total_amount) || 0)
      if (sortBy === 'total-low') return (Number(left.total_amount) || 0) - (Number(right.total_amount) || 0)
      const leftDate = invoiceDate(left.invoice_date)?.getTime() || 0
      const rightDate = invoiceDate(right.invoice_date)?.getTime() || 0
      return sortBy === 'date-oldest' ? leftDate - rightDate : rightDate - leftDate
    })
  }, [invoices, search, statusFilter, dateFrom, dateTo, sortBy])

  const pageCount = Math.max(1, Math.ceil(filteredInvoices.length / PAGE_SIZE))
  const safePage = Math.min(page, pageCount)
  const visibleInvoices = filteredInvoices.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)

  function updateTableFilter(setter, value) {
    setter(value)
    setPage(1)
  }

  const monthlyData = useMemo(() => {
    return REPORT_MONTHS.map((month) => {
      const total = invoices.reduce((sum, invoice) => {
        const parsed = invoiceDate(invoice.invoice_date)
        const invoiceKey = parsed && `${parsed.getFullYear()}-${String(parsed.getMonth() + 1).padStart(2, '0')}`
        return sum + (invoiceKey === month.key ? Number(invoice.total_amount) || 0 : 0)
      }, 0)
      return { ...month, total }
    })
  }, [invoices])

  const vendorData = useMemo(() => {
    const totals = new Map()
    invoices.forEach((invoice) => {
      const vendor = invoice.vendor_name || 'Unknown vendor'
      const current = totals.get(vendor) || { name: vendor, count: 0, total: 0 }
      current.count += 1
      current.total += Number(invoice.total_amount) || 0
      totals.set(vendor, current)
    })
    return [...totals.values()].sort((a, b) => b.total - a.total).slice(0, 6)
  }, [invoices])

  async function handleUpload() {
    if (!files.length) {
      setNotice({ type: 'warning', text: 'Choose a PDF or image invoice first.' })
      return
    }
    if (files.length > 10) {
      setNotice({ type: 'error', text: 'Upload a maximum of 10 files at a time.' })
      return
    }
    const invalidFile = files.find((candidate) => {
      const extension = candidate.name.split('.').pop()?.toLowerCase()
      return !['pdf', 'jpg', 'jpeg', 'png'].includes(extension) || candidate.size > 25 * 1024 * 1024
    })
    if (invalidFile) {
      setNotice({ type: 'error', text: `${invalidFile.name} is unsupported or exceeds the 25 MB file limit.` })
      return
    }
    setUploadBusy(true)
    setUploadProgress(0)
    setNotice(null)
    const formData = new FormData()
    files.forEach((candidate) => formData.append('files', candidate))
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${API_BASE}/upload`)
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) setUploadProgress(Math.round((event.loaded / event.total) * 100))
    }
    xhr.onload = async () => {
      setUploadBusy(false)
      let data
      try {
        data = JSON.parse(xhr.responseText)
      } catch {
        setNotice({ type: 'error', text: 'The server returned an unreadable upload response.' })
        return
      }
      if (xhr.status < 200 || xhr.status >= 300) {
        setNotice({ type: 'error', text: data.error || 'Upload failed.' })
        return
      }
      const uploadedJobs = Array.isArray(data.jobs) ? data.jobs : data.job ? [data.job] : []
      setJobs((current) => [...uploadedJobs, ...current.filter(
        (existing) => !uploadedJobs.some((uploaded) => uploaded.job_id === existing.job_id),
      )])
      setFiles([])
      setUploadProgress(100)
      setNotice({
        type: uploadedJobs.some((job) => job.status === 'Failed') ? 'error' : 'success',
        text: uploadedJobs.map((job) => `${job.filename}: ${job.message}`).join(' '),
      })
      await loadInvoices(false)
    }
    xhr.onerror = () => {
      setUploadBusy(false)
      setNotice({
        type: 'error',
        text: `Could not reach ${API_BASE}. Check the deployed API URL and allow this website in the Flask CORS settings.`,
      })
    }
    xhr.send(formData)
  }

  function chooseFiles(chosenFiles) {
    if (!chosenFiles?.length) return
    setFiles(Array.from(chosenFiles))
    setNotice(null)
  }

  function openEditor(invoice) {
    setSelected(null)
    setEditing({
      ...invoice,
      items: (invoice.items || []).map((item) => ({ ...item })),
      review_reasons: [...(invoice.review_reasons || [])],
    })
  }

  function updateEditingField(field, value) {
    setEditing((current) => ({ ...current, [field]: value }))
  }

  function updateItem(index, field, value) {
    setEditing((current) => ({
      ...current,
      items: current.items.map((item, itemIndex) => itemIndex === index
        ? { ...item, [field]: value }
        : item),
    }))
  }

  function recalculateTotals() {
    const amounts = editing.items.map((item) => Number(item.amount)).filter(Number.isFinite)
    if (!amounts.length) {
      setNotice({ type: 'warning', text: 'Add item amounts before recalculating the subtotal.' })
      return
    }
    const subtotal = amounts.reduce((sum, amount) => sum + amount, 0)
    const tax = Number(editing.tax_amount) || 0
    setEditing((current) => ({
      ...current,
      subtotal: subtotal.toFixed(2),
      total_amount: (subtotal + tax).toFixed(2),
    }))
  }

  async function saveCorrections(event) {
    event.preventDefault()
    setSaving(true)
    try {
      const payload = {
        ...editing,
        subtotal: editing.subtotal === '' || editing.subtotal === null ? null : Number(editing.subtotal),
        tax_amount: editing.tax_amount === '' || editing.tax_amount === null ? null : Number(editing.tax_amount),
        total_amount: editing.total_amount === '' || editing.total_amount === null ? null : Number(editing.total_amount),
        items: editing.items.map((item) => ({
          ...item,
          quantity: item.quantity === '' || item.quantity === null ? null : Number(item.quantity),
          unit_price: item.unit_price === '' || item.unit_price === null ? null : Number(item.unit_price),
          amount: item.amount === '' || item.amount === null ? null : Number(item.amount),
        })),
      }
      const response = await fetch(`${API_BASE}/invoices/${editing.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.error || 'Could not save corrections')
      setEditing(null)
      setNotice({
        type: data.invoice.needs_review ? 'warning' : 'success',
        text: data.invoice.needs_review
          ? 'Corrections saved; this invoice still needs review.'
          : 'Corrections saved and invoice validation passed.',
      })
      await loadInvoices(false)
    } catch (error) {
      setNotice({ type: 'error', text: error.message })
    } finally {
      setSaving(false)
    }
  }

  function downloadCsv() {
    window.location.assign(`${API_BASE}/invoices/export.csv`)
  }

  function renderInvoiceTable(records, showFilters = true) {
    return (
      <>
        {showFilters && (
          <div className="table-toolbar">
            <label className="search-field">
              <Icon name="search" size={17} />
              <input value={search} onChange={(event) => updateTableFilter(setSearch, event.target.value)} placeholder="Search invoice, vendor or customer" />
            </label>
            <select value={statusFilter} onChange={(event) => updateTableFilter(setStatusFilter, event.target.value)} aria-label="Filter by status">
              <option>All statuses</option>
              <option>Processed</option>
              <option>Needs Review</option>
            </select>
            <input type="date" value={dateFrom} onChange={(event) => updateTableFilter(setDateFrom, event.target.value)} aria-label="From date" />
            <input type="date" value={dateTo} onChange={(event) => updateTableFilter(setDateTo, event.target.value)} aria-label="To date" />
            <select value={sortBy} onChange={(event) => updateTableFilter(setSortBy, event.target.value)} aria-label="Sort invoices">
              <option value="date-newest">Newest date</option>
              <option value="date-oldest">Oldest date</option>
              <option value="total-high">Highest total</option>
              <option value="total-low">Lowest total</option>
            </select>
          </div>
        )}
        {loading ? <div className="loading-state"><span className="spinner" /> Loading invoice records</div> : records.length === 0 ? (
          <div className="empty-state">
            <span className="empty-icon"><Icon name="file" size={23} /></span>
            <strong>{showFilters && (search || statusFilter !== 'All statuses' || dateFrom || dateTo) ? 'No matching invoices' : 'No invoices yet'}</strong>
            <p>{showFilters ? 'Try another search or filter, or upload an invoice to get started.' : 'There are no invoice records in this view.'}</p>
            <button className="button button-secondary" onClick={() => setActivePage('upload')}>Upload invoice</button>
          </div>
        ) : (
          <div className="table-scroll">
            <table className="invoice-table">
              <thead><tr>
                <th>Invoice</th><th>Vendor / customer</th><th>Date</th><th>Subtotal</th><th>Tax</th><th>Total</th><th>Status</th><th aria-label="Open details" />
              </tr></thead>
              <tbody>
                {records.map((invoice) => (
                  <tr key={invoice.id} onClick={() => setSelected(invoice)}>
                    <td><span className="invoice-id">{invoice.invoice_number || 'No invoice number'}</span><small>{invoice.file_name || 'Invoice record'}</small></td>
                    <td><span className="vendor-name">{invoice.vendor_name || 'Unknown vendor'}</span><small>{invoice.customer_name || 'Customer not identified'}</small></td>
                    <td>{invoice.invoice_date || '—'}</td>
                    <td>{money(invoice.subtotal, invoice.currency)}</td><td>{money(invoice.tax_amount, invoice.currency)}</td><td className="amount-cell">{money(invoice.total_amount, invoice.currency)}</td>
                    <td><StatusBadge status={statusOf(invoice)} /></td>
                    <td><button className="icon-button row-open" aria-label="View invoice" onClick={(event) => { event.stopPropagation(); setSelected(invoice) }}><Icon name="chevron" size={17} /></button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {showFilters && records.length > 0 && (
          <div className="pagination">
            <span>Showing {Math.min((safePage - 1) * PAGE_SIZE + 1, filteredInvoices.length)}–{Math.min(safePage * PAGE_SIZE, filteredInvoices.length)} of {filteredInvoices.length}</span>
            <div>
              <button className="button button-secondary" disabled={safePage <= 1} onClick={() => setPage((current) => Math.max(1, current - 1))}>Previous</button>
              <span className="page-number">{safePage} / {pageCount}</span>
              <button className="button button-secondary" disabled={safePage >= pageCount} onClick={() => setPage((current) => Math.min(pageCount, current + 1))}>Next</button>
            </div>
          </div>
        )}
      </>
    )
  }

  function renderUploadPage() {
    return (
      <div className="page-stack">
        <section className="panel upload-panel">
          <div className="panel-heading">
            <div><p className="overline">New document</p><h2>Upload an invoice</h2><p>Choose an invoice document and save it to the local processing queue.</p></div>
          </div>
          <div
            className={`drop-zone${dragging ? ' is-dragging' : ''}${files.length ? ' has-file' : ''}`}
            onDragOver={(event) => { event.preventDefault(); setDragging(true) }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => { event.preventDefault(); setDragging(false); chooseFiles(event.dataTransfer.files) }}
          >
            <input id="invoice-file" type="file" multiple accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" onChange={(event) => chooseFiles(event.target.files)} />
            <span className="drop-icon"><Icon name="upload" size={23} /></span>
            <strong>{files.length === 1 ? files[0].name : files.length ? `${files.length} invoices selected` : 'Drop your invoice here'}</strong>
            <p>{files.length ? `${(files.reduce((total, candidate) => total + candidate.size, 0) / (1024 * 1024)).toFixed(2)} MB total · Ready to upload` : 'or browse files from your computer'}</p>
            {files.length > 1 && <ul className="selected-files">{files.map((candidate) => <li key={`${candidate.name}-${candidate.lastModified}`}>{candidate.name}</li>)}</ul>}
            <label className="button button-secondary browse-button" htmlFor="invoice-file">Browse files</label>
            <small>PDF, JPG, JPEG or PNG · 25 MB per file · Up to 10 files</small>
          </div>
          {uploadBusy && (
            <div className="progress-wrap">
              <div className="progress-label"><span>Uploading documents…</span><strong>{uploadProgress}%</strong></div>
              <div className="progress-track"><span style={{ width: `${uploadProgress}%` }} /></div>
            </div>
          )}
          <div className="upload-actions">
            <span>Original files are stored locally and exposed only through document endpoints.</span>
            <button className="button button-primary" disabled={uploadBusy || !files.length} onClick={handleUpload}>
              {uploadBusy ? <><span className="button-spinner" /> Uploading</> : `Upload ${files.length || ''} invoice${files.length === 1 ? '' : files.length ? 's' : ''}`}
            </button>
          </div>
        </section>

        <section className="panel workflow-note">
          <span className="workflow-icon"><Icon name="clock" size={20} /></span>
          <div>
            <h3>Automatic processing</h3>
            <p>Uploaded documents are queued automatically. Processing results and any errors appear below; an invoice is saved only after extraction and validation succeed.</p>
          </div>
        </section>

        {jobs.length > 0 && (
          <section className="panel">
            <div className="panel-heading"><div><p className="overline">Recent activity</p><h2>Upload and extraction status</h2></div></div>
            <div className="job-list">
              {jobs.map((job) => (
                <article className="job-row" key={job.job_id}>
                  <div className="job-file"><span className="file-tile"><Icon name="file" /></span><span><strong>{job.filename}</strong><small>{job.message}</small>{job.file_url && <a href={apiFileUrl(job.file_url)} target="_blank" rel="noreferrer">View uploaded document</a>}</span></div>
                  <StatusBadge status={jobStatusLabel(job.status)} />
                </article>
              ))}
            </div>
          </section>
        )}
      </div>
    )
  }

  function renderDashboard() {
    const maxMonthly = Math.max(1, ...monthlyData.map((item) => item.total))
    const recent = [...invoices].sort((a, b) => (invoiceDate(b.invoice_date)?.getTime() || 0) - (invoiceDate(a.invoice_date)?.getTime() || 0)).slice(0, 5)
    return (
      <div className="page-stack">
        <section className="metric-grid">
          <MetricCard label="Total invoices" value={invoices.length} icon="file" tone="blue" detail="All stored records" />
          <MetricCard label="Successfully processed" value={processedInvoices.length} icon="check" tone="green" detail={`${invoices.length ? Math.round((processedInvoices.length / invoices.length) * 100) : 0}% of all invoices`} />
          <MetricCard label="Requires review" value={reviewInvoices.length} icon="alert" tone="amber" detail="Missing or inconsistent fields" />
          <MetricCard label="Total invoice amount" value={money(totalAmount)} icon="chart" tone="violet" detail="Sum of extracted totals" />
        </section>

        <div className="dashboard-grid">
          <section className="panel chart-panel">
            <div className="panel-heading"><div><p className="overline">Overview</p><h2>Monthly invoice totals</h2></div><span className="quiet-label">Last 6 months</span></div>
            {invoices.length === 0 ? <ChartEmpty /> : (
              <div className="bar-chart">
                {monthlyData.map((month) => (
                  <div className="bar-column" key={month.key} title={`${month.label}: ${money(month.total)}`}>
                    <span className="bar-value">{month.total ? money(month.total) : ''}</span>
                    <div className="bar-track"><span style={{ height: `${Math.max(month.total ? 9 : 0, month.total / maxMonthly * 100)}%` }} /></div>
                    <small>{month.label}</small>
                  </div>
                ))}
              </div>
            )}
          </section>
          <section className="panel status-panel">
            <div className="panel-heading"><div><p className="overline">Quality</p><h2>Processing status</h2></div></div>
            <div className="status-total"><strong>{invoices.length}</strong><span>invoices tracked</span></div>
            <div className="stacked-track"><span className="stacked-ok" style={{ width: `${invoices.length ? processedInvoices.length / invoices.length * 100 : 0}%` }} /><span className="stacked-review" style={{ width: `${invoices.length ? reviewInvoices.length / invoices.length * 100 : 0}%` }} /></div>
            <div className="legend-row"><span><i className="legend-dot green" />Processed</span><strong>{processedInvoices.length}</strong></div>
            <div className="legend-row"><span><i className="legend-dot amber" />Needs review</span><strong>{reviewInvoices.length}</strong></div>
            <div className="legend-row"><span><i className="legend-dot red" />Failed processing jobs</span><strong>{failedJobs}</strong></div>
            <button className="text-button" onClick={() => setActivePage('review')}>View review queue <Icon name="arrow" size={14} /></button>
          </section>
        </div>

        <section className="panel">
          <div className="panel-heading">
            <div><p className="overline">Latest activity</p><h2>Recent invoices</h2></div>
            <button className="button button-secondary" onClick={() => setActivePage('invoices')}>View all invoices <Icon name="chevron" size={15} /></button>
          </div>
          {renderInvoiceTable(recent, false)}
        </section>
      </div>
    )
  }

  function renderInvoicesPage() {
    return <section className="panel">{renderInvoiceTable(visibleInvoices)}</section>
  }

  function renderReviewPage() {
    return (
      <div className="page-stack">
        <section className="review-summary"><span className="review-symbol"><Icon name="alert" size={21} /></span><div><strong>{reviewInvoices.length} invoice{reviewInvoices.length === 1 ? '' : 's'} need attention</strong><p>Open a record to review missing or inconsistent values, then save corrections.</p></div></section>
        <section className="panel">
          {reviewInvoices.length === 0 && !loading ? (
            <div className="empty-state"><span className="empty-icon success"><Icon name="check" size={24} /></span><strong>Your review queue is clear</strong><p>Records flagged by extraction will appear here.</p></div>
          ) : renderInvoiceTable(reviewInvoices, false)}
        </section>
      </div>
    )
  }

  function renderReportsPage() {
    const maxMonthly = Math.max(1, ...monthlyData.map((item) => item.total))
    const maxVendor = Math.max(1, ...vendorData.map((item) => item.total))
    const taxTotal = invoices.reduce((sum, invoice) => sum + (Number(invoice.tax_amount) || 0), 0)
    return (
      <div className="page-stack">
        <section className="report-actions"><div><p className="overline">Insights</p><h2>Invoice analytics</h2><p>Summaries are calculated from the invoice records currently stored in Flask.</p></div><button className="button button-primary" onClick={downloadCsv}><Icon name="download" size={16} /> Export CSV</button></section>
        <section className="metric-grid report-metrics">
          <MetricCard label="Invoice value" value={money(totalAmount)} icon="chart" tone="blue" detail={`${invoices.length} invoice records`} />
          <MetricCard label="Tax extracted" value={money(taxTotal)} icon="file" tone="violet" detail="Sum of recorded tax values" />
          <MetricCard label="Processed" value={processedInvoices.length} icon="check" tone="green" detail="Passed current validation" />
          <MetricCard label="Needs review" value={reviewInvoices.length} icon="alert" tone="amber" detail="Flagged for manual review" />
        </section>
        <div className="dashboard-grid">
          <section className="panel chart-panel"><div className="panel-heading"><div><p className="overline">By period</p><h2>Monthly totals</h2></div></div>
            {invoices.length === 0 ? <ChartEmpty /> : <div className="bar-chart">{monthlyData.map((month) => <div className="bar-column" key={month.key} title={money(month.total)}><span className="bar-value">{month.total ? money(month.total) : ''}</span><div className="bar-track"><span style={{ height: `${Math.max(month.total ? 8 : 0, month.total / maxMonthly * 100)}%` }} /></div><small>{month.label}</small></div>)}</div>}
          </section>
          <section className="panel vendor-panel"><div className="panel-heading"><div><p className="overline">Top suppliers</p><h2>Vendor summary</h2></div></div>
            {vendorData.length === 0 ? <ChartEmpty /> : <div className="vendor-bars">{vendorData.map((vendor) => <div className="vendor-bar-row" key={vendor.name}><div className="vendor-bar-meta"><span>{vendor.name}</span><strong>{money(vendor.total)}</strong></div><div className="vendor-bar-track"><span style={{ width: `${Math.max(3, vendor.total / maxVendor * 100)}%` }} /></div><small>{vendor.count} invoice{vendor.count === 1 ? '' : 's'}</small></div>)}</div>}
          </section>
        </div>
        <section className="panel report-tax"><div><p className="overline">Tax overview</p><h2>Tax amount captured</h2><p>Totals include only values present in saved invoice records. Missing tax values remain unestimated.</p></div><strong>{money(taxTotal)}</strong></section>
      </div>
    )
  }

  function renderSettingsPage() {
    return (
      <div className="page-stack settings-grid">
        <section className="panel about-panel"><span className="settings-mark">ID</span><p className="overline">About this project</p><h2>Bill & Invoice Data Extraction System</h2><p>A local invoice workspace combining a React dashboard, Flask APIs, MySQL persistence, and automatic Python-based document extraction.</p></section>
        <section className="panel"><div className="panel-heading"><div><p className="overline">Technology</p><h2>Project stack</h2></div></div><div className="technology-list"><TechRow name="Frontend" value="React · Vite · CSS" /><TechRow name="Backend" value="Python · Flask" /><TechRow name="Storage" value="MySQL · SQLAlchemy" /><TechRow name="Extraction" value="PyMuPDF · Tesseract OCR" /><TechRow name="Documents" value="Local PDF and image files" /></div></section>
        <section className="panel workflow-settings"><div className="panel-heading"><div><p className="overline">Document processing</p><h2>Automatic extraction</h2></div></div><p>Invoices are extracted and validated in the background. Records are saved only after processing has completed successfully. Failed jobs remain visible with a clear reason.</p></section>
        <section className="panel storage-panel"><div className="panel-heading"><div><p className="overline">Local storage</p><h2>Data and privacy</h2></div></div><p>Invoice records are stored in the configured MySQL database. The legacy <code>server\data.json</code> remains unchanged as the migration source. Uploaded source documents remain in <code>server\uploads\</code>; database credentials and the optional extraction callback secret belong in the ignored local <code>server\.env</code> file.</p><button className="button button-secondary" onClick={downloadCsv}><Icon name="download" size={15} /> Export invoice data</button></section>
      </div>
    )
  }

  let pageContent
  if (activePage === 'dashboard') pageContent = renderDashboard()
  else if (activePage === 'upload') pageContent = renderUploadPage()
  else if (activePage === 'invoices') pageContent = renderInvoicesPage()
  else if (activePage === 'review') pageContent = renderReviewPage()
  else if (activePage === 'reports') pageContent = renderReportsPage()
  else pageContent = renderSettingsPage()

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-lockup"><span className="brand-mark">I</span><span>Invoice<span className="brand-light">Flow</span><small>DOCUMENT WORKSPACE</small></span></div>
        <p className="nav-caption">WORKSPACE</p>
        <nav className="side-nav" aria-label="Main navigation">
          {NAV_ITEMS.map((item) => (
            <button key={item.id} className={activePage === item.id ? 'nav-item active' : 'nav-item'} onClick={() => setActivePage(item.id)}>
              <Icon name={item.icon} size={18} /><span>{item.label}</span>
              {item.id === 'review' && reviewInvoices.length > 0 && <span className="nav-count">{reviewInvoices.length}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-spacer" />
        <div className="sidebar-help"><span className="help-mark">?</span><div><strong>Need a hand?</strong><small>Review the setup guide</small></div><Icon name="chevron" size={15} /></div>
        <div className="sidebar-profile"><span className="avatar">AD</span><span><strong>Project Admin</strong><small>Local workspace</small></span><span className="profile-menu">···</span></div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="mobile-brand"><span className="brand-mark">I</span> InvoiceFlow</div>
          <div className="breadcrumbs"><span>Workspace</span><Icon name="chevron" size={13} /><strong>{nav.label}</strong></div>
          <div className="topbar-actions"><span className="connection-indicator"><i /> Local API</span><button className="icon-button" aria-label="Refresh invoice data" onClick={() => loadInvoices()}><Icon name="refresh" /></button><div className="top-profile"><span className="avatar">AD</span><span>Admin</span></div></div>
        </header>
        <div className="content-area">
          <div className="page-heading">
            <div><p className="overline">INVOICE MANAGEMENT</p><h1>{nav.label}</h1><p>{pageSubtitle(activePage)}</p></div>
            <div className="heading-actions">
              {activePage === 'dashboard' && <button className="button button-primary" onClick={() => setActivePage('upload')}><Icon name="upload" size={16} /> Upload invoice</button>}
              {activePage === 'invoices' && <button className="button button-secondary" onClick={downloadCsv}><Icon name="download" size={16} /> Export CSV</button>}
            </div>
          </div>
          {notice && <div className={`notice ${notice.type}`} role="status"><span>{notice.type === 'success' ? '✓' : notice.type === 'error' ? '!' : 'i'}</span><p>{notice.text}</p><button className="icon-button" aria-label="Dismiss notification" onClick={() => setNotice(null)}><Icon name="close" size={15} /></button></div>}
          {pageContent}
          <footer className="app-footer"><span>InvoiceFlow <span>·</span> Local document workspace</span><span>React · Flask · Python OCR</span></footer>
        </div>
      </main>

      {selected && <InvoiceDetails invoice={selected} onClose={() => setSelected(null)} onEdit={() => openEditor(selected)} />}
      {editing && <EditInvoice invoice={editing} updateField={updateEditingField} updateItem={updateItem} onAddItem={() => updateEditingField('items', [...editing.items, { item_name: '', quantity: null, unit_price: null, amount: null }])} onRemoveItem={(index) => updateEditingField('items', editing.items.filter((_, itemIndex) => itemIndex !== index))} onRecalculate={recalculateTotals} onClose={() => setEditing(null)} onSave={saveCorrections} saving={saving} />}
    </div>
  )
}

function pageSubtitle(page) {
  const descriptions = {
    dashboard: 'An at-a-glance view of your invoice operations.',
    upload: 'Add a document to your local invoice processing workflow.',
    invoices: 'Search, filter, and review invoices saved in your workspace.',
    review: 'Resolve extraction gaps and validate invoice values.',
    reports: 'Explore invoice totals, vendor activity, and tax captured.',
    settings: 'Project details, storage locations, and workflow status.',
  }
  return descriptions[page] || ''
}

function StatusBadge({ status }) {
  const normalized = String(status || '').toLowerCase()
  const tone = normalized.includes('review') || normalized.includes('processing')
    ? 'warning'
    : normalized.includes('fail') || normalized.includes('error')
      ? 'danger'
      : 'success'
  return <span className={`status-badge ${tone}`}><i />{status || 'Unknown'}</span>
}

function MetricCard({ label, value, icon, tone, detail }) {
  return <article className="metric-card"><span className={`metric-icon ${tone}`}><Icon name={icon} size={19} /></span><span className="metric-label">{label}</span><strong className="metric-value">{value}</strong><small>{detail}</small></article>
}

function ChartEmpty() {
  return <div className="chart-empty"><span className="empty-icon"><Icon name="chart" /></span><p>Invoice activity will appear here once records are available.</p></div>
}

function TechRow({ name, value }) {
  return <div className="tech-row"><span>{name}</span><strong>{value}</strong></div>
}

function InvoiceDetails({ invoice, onClose, onEdit }) {
  const documentUrl = invoice.file_name ? `${API_BASE}/files/${encodeURIComponent(invoice.file_name)}` : null
  const isImage = /\.(png|jpe?g)$/i.test(invoice.file_name || '')
  return (
    <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}>
      <section className="details-modal" role="dialog" aria-modal="true" aria-labelledby="invoice-detail-title">
        <header className="modal-top"><div><p className="overline">INVOICE RECORD</p><h2 id="invoice-detail-title">{invoice.invoice_number || 'Invoice details'}</h2></div><button className="icon-button" onClick={onClose} aria-label="Close details"><Icon name="close" /></button></header>
        <div className="details-banner"><div><span className="detail-vendor">{invoice.vendor_name || 'Vendor not identified'}</span><small>Customer · {invoice.customer_name || 'Not identified'}</small></div><StatusBadge status={statusOf(invoice)} /></div>
        <div className="details-grid">
          <DetailValue label="Invoice date" value={invoice.invoice_date} />
          <DetailValue label="Invoice number" value={invoice.invoice_number} />
          <DetailValue label="Currency" value={invoice.currency} />
          <DetailValue label="Subtotal" value={money(invoice.subtotal, invoice.currency)} />
          <DetailValue label="Tax / GST" value={money(invoice.tax_amount, invoice.currency)} />
          <DetailValue label="Total amount" value={money(invoice.total_amount, invoice.currency)} strong />
          <DetailValue label="Extraction method" value={invoice.extraction_method || 'Not provided'} />
        </div>
        {(invoice.review_reasons || []).length > 0 && <div className="review-reasons"><strong>Review reasons</strong><p>{invoice.review_reasons.join(' · ')}</p></div>}
        <div className="details-section-heading"><h3>Line items</h3><span>{(invoice.items || []).length} items</span></div>
        <div className="table-scroll detail-items-scroll"><table className="detail-items"><thead><tr><th>Description</th><th>Qty</th><th>Unit price</th><th>Amount</th></tr></thead><tbody>
          {(invoice.items || []).length ? invoice.items.map((item, index) => <tr key={index}><td>{item.item_name || '—'}</td><td>{item.quantity ?? '—'}</td><td>{money(item.unit_price, invoice.currency)}</td><td>{money(item.amount, invoice.currency)}</td></tr>) : <tr><td colSpan="4">No item details extracted.</td></tr>}
        </tbody></table></div>
        {documentUrl && <div className="document-section"><div className="details-section-heading"><h3>Original document</h3><a href={documentUrl} target="_blank" rel="noreferrer">Open document <Icon name="arrow" size={13} /></a></div><div className="document-preview">{isImage ? <img src={documentUrl} alt="Uploaded invoice" /> : <iframe title="Invoice PDF preview" src={documentUrl} />}</div><small>{invoice.file_name}</small></div>}
        {invoice.raw_ocr_text && <details className="raw-text"><summary>View extracted text</summary><pre>{invoice.raw_ocr_text}</pre></details>}
        <footer className="modal-footer"><span>{invoice.validation?.amounts_consistent === false ? 'Amount validation did not pass.' : invoice.needs_review ? 'Manual review is recommended.' : 'Validation status is clear.'}</span><div><button className="button button-secondary" onClick={onClose}>Close</button><button className="button button-primary" onClick={onEdit}>Edit details</button></div></footer>
      </section>
    </div>
  )
}

function DetailValue({ label, value, strong }) {
  return <div className="detail-value"><small>{label}</small><strong className={strong ? 'highlight' : ''}>{value || '—'}</strong></div>
}

function EditInvoice({ invoice, updateField, updateItem, onAddItem, onRemoveItem, onRecalculate, onClose, onSave, saving }) {
  return (
    <div className="modal-backdrop edit-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}>
      <form className="edit-modal" onSubmit={onSave} role="dialog" aria-modal="true" aria-labelledby="edit-invoice-title">
        <header className="modal-top"><div><p className="overline">MANUAL CORRECTION</p><h2 id="edit-invoice-title">Edit invoice details</h2></div><button type="button" className="icon-button" onClick={onClose} aria-label="Close editor"><Icon name="close" /></button></header>
        <div className="edit-fields">
          <label>Invoice number<input value={invoice.invoice_number || ''} onChange={(event) => updateField('invoice_number', event.target.value)} /></label>
          <label>Invoice date<input value={invoice.invoice_date || ''} onChange={(event) => updateField('invoice_date', event.target.value)} placeholder="DD-MM-YYYY" /></label>
          <label>Vendor name<input value={invoice.vendor_name || ''} onChange={(event) => updateField('vendor_name', event.target.value)} /></label>
          <label>Customer name<input value={invoice.customer_name || ''} onChange={(event) => updateField('customer_name', event.target.value)} /></label>
          <label>Currency code<input maxLength="3" value={invoice.currency || ''} onChange={(event) => updateField('currency', event.target.value.toUpperCase())} placeholder="e.g. INR" /></label>
          <label>Subtotal<input type="number" step="0.01" value={invoice.subtotal ?? ''} onChange={(event) => updateField('subtotal', event.target.value)} /></label>
          <label>Tax / GST<input type="number" step="0.01" value={invoice.tax_amount ?? ''} onChange={(event) => updateField('tax_amount', event.target.value)} /></label>
          <label>Grand total<input type="number" step="0.01" value={invoice.total_amount ?? ''} onChange={(event) => updateField('total_amount', event.target.value)} /></label>
        </div>
        <section className="edit-items"><div className="edit-items-heading"><div><h3>Line items</h3><p>Update quantities, unit prices, and amounts.</p></div><button type="button" className="button button-secondary small" onClick={onAddItem}>Add item</button></div>
          {invoice.items.map((item, index) => <div className="edit-item-row" key={index}>
            <input aria-label={`Item ${index + 1} description`} placeholder="Description" value={item.item_name || ''} onChange={(event) => updateItem(index, 'item_name', event.target.value)} />
            <input aria-label={`Item ${index + 1} quantity`} placeholder="Qty" type="number" step="any" value={item.quantity ?? ''} onChange={(event) => updateItem(index, 'quantity', event.target.value)} />
            <input aria-label={`Item ${index + 1} unit price`} placeholder="Unit price" type="number" step="0.01" value={item.unit_price ?? ''} onChange={(event) => updateItem(index, 'unit_price', event.target.value)} />
            <input aria-label={`Item ${index + 1} amount`} placeholder="Amount" type="number" step="0.01" value={item.amount ?? ''} onChange={(event) => updateItem(index, 'amount', event.target.value)} />
            <button type="button" className="remove-item" aria-label={`Remove item ${index + 1}`} onClick={() => onRemoveItem(index)}><Icon name="close" size={15} /></button>
          </div>)}
          {invoice.items.length === 0 && <p className="no-items">No line items yet. Add one to include invoice details.</p>}
        </section>
        <button type="button" className="text-button recalculate-button" onClick={onRecalculate}>Recalculate subtotal and total <Icon name="refresh" size={14} /></button>
        <label className="review-toggle"><input type="checkbox" checked={Boolean(invoice.needs_review)} onChange={(event) => updateField('needs_review', event.target.checked)} /><span>Keep this invoice marked for review</span></label>
        <footer className="modal-footer"><span>Saving recalculates the validation status.</span><div><button type="button" className="button button-secondary" onClick={onClose}>Cancel</button><button type="submit" className="button button-primary" disabled={saving}>{saving ? 'Saving…' : 'Save corrections'}</button></div></footer>
      </form>
    </div>
  )
}

export default App
