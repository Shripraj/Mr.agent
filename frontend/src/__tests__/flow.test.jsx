// End-to-end UI test: renders the real React app and talks to a RUNNING backend (python app.py on :5000).
import { vi, test, expect, beforeAll } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import React from 'react'

vi.mock('react-plotly.js/factory', () => ({ default: () => () => <div data-testid="plot" /> }))
vi.mock('plotly.js-basic-dist-min', () => ({ default: {} }))
import App from '../App.jsx'

const BASE = 'http://localhost:5000'
const readText = (file) => new Promise((res) => { const r = new FileReader(); r.onload = () => res(r.result); r.readAsText(file) })
beforeAll(() => {
  const realFetch = globalThis.fetch
  window.confirm = () => true
  URL.createObjectURL = () => 'blob:test'; URL.revokeObjectURL = () => {}; HTMLAnchorElement.prototype.click = function () { window.__saved = this.download }
  globalThis.fetch = async (url, opts = {}) => {
    if (opts.body instanceof FormData) {          // jsdom FormData -> hand-built multipart body for Node's fetch
      const b = '----t' + Math.random().toString(16).slice(2); let body = ''
      for (const [k, v] of opts.body.entries()) {
        body += `--${b}\r\nContent-Disposition: form-data; name="${k}"` + (typeof v === 'string' ? `\r\n\r\n${v}\r\n` : `; filename="${v.name}"\r\nContent-Type: text/csv\r\n\r\n${await readText(v)}\r\n`)
      }
      opts = { ...opts, body: body + `--${b}--\r\n`, headers: { 'Content-Type': `multipart/form-data; boundary=${b}` } }
    }
    return realFetch(url.startsWith('/') ? BASE + url : url, opts)
  }
})

const CSV = (() => {
  let s = 'order_date,region,units,price,marketing_spend,revenue\n'
  for (let i = 0; i < 120; i++) { const m = 500 + ((i * 37) % 900), u = Math.round(m / 50 + (i % 5)); s += `2024-${String(1 + (i % 12)).padStart(2, '0')}-${String(1 + (i % 27)).padStart(2, '0')},${['North', 'South', 'East'][i % 3]},${u},${20 + (i % 7)},${m},${u * (20 + (i % 7)) + (i % 11)}\n` }
  return s
})()

test('full journey: upload → plan → insights → report → chat', async () => {
  const user = userEvent.setup()
  render(<App />)
  await user.upload(screen.getByLabelText('Dataset file'), new File([CSV], 'sales.csv', { type: 'text/csv' }))
  await user.type(screen.getByLabelText('Business problem'), 'Understand revenue drivers')
  await user.type(screen.getByLabelText('Questions'), 'What is the average revenue?{Enter}Which region has the highest average revenue?{Enter}What are the main drivers of revenue?')
  await user.click(screen.getByText('Continue'))

  // Step 2: KPIs, operations and ML options are shown
  await screen.findByText('Data overview and plan', {}, { timeout: 30000 })
  expect(screen.getByText('Rows').nextSibling.textContent).toBe('120')
  expect(screen.getByText('Machine learning models')).toBeTruthy()
  await user.selectOptions(screen.getByLabelText('Operation'), 'strip_whitespace')
  await user.selectOptions(screen.getByLabelText('Column'), 'region')
  await user.click(screen.getByText('Add'))
  expect(screen.getByText('added')).toBeTruthy()
  await user.click(screen.getByText('Approve and run'))

  // Step 3: editable insights (landed after the analysis ran)
  await screen.findByText('Request changes', {}, { timeout: 60000 })
  expect(screen.getAllByTestId('plot').length).toBeGreaterThan(0)
  const ans = screen.getByLabelText('Answer', { selector: '#answer0' })
  await user.type(ans, ' (reviewed)')
  await user.type(screen.getByLabelText('Describe the change'), 'make Q2 shorter')
  await user.click(screen.getByText('Save edits'))
  await waitFor(() => expect(screen.getByText('Version 2')).toBeTruthy())
  await user.click(screen.getByText('Apply changes'))
  await waitFor(() => expect(screen.getByText('Version 3')).toBeTruthy())
  await user.click(screen.getByText('Approve insights'))

  // Step 4: report, save
  await screen.findByText('Final report', { selector: 'h1' }, { timeout: 60000 })
  expect(screen.getByText('Final report (PDF)')).toBeTruthy()
  await user.clear(screen.getByLabelText('File name')); await user.type(screen.getByLabelText('File name'), 'UI test run')
  await user.click(screen.getByText('Save to computer', { selector: 'button' }))
  await waitFor(() => expect(screen.getByText('Downloaded as UI test run.zip')).toBeTruthy())

  expect(window.__saved).toBe('UI test run.zip')
  // Assistant (RAG)
  await user.click(screen.getAllByText('Ask')[0])
  await user.type(screen.getByLabelText('Message'), 'Which region has the highest average revenue?')
  await user.click(screen.getByText('Send'))
  await waitFor(() => expect(screen.getAllByText(/highest/i).length).toBeGreaterThan(1), { timeout: 20000 })
})
