import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { duplicateJob, job } from '../../test/fixtures'
import { OutcomeLine, PipelineBar, PipelineStages, isFinished, jobOutcome } from './PipelineProgress'

describe('jobOutcome', () => {
  it('reads each terminal state from the job', () => {
    expect(jobOutcome(job())).toEqual({ kind: 'done', version: 1 })
    expect(jobOutcome(job({ version: 2 }))).toEqual({ kind: 'done', version: 2 })
    expect(jobOutcome(duplicateJob())).toMatchObject({ kind: 'duplicate', of: 'doc_existing' })
    expect(jobOutcome(job({ done: 2, current: 'error' }))).toMatchObject({ kind: 'error', message: 'The file could not be read.' })
  })

  it('reports the running stage', () => {
    const outcome = jobOutcome(job({ done: 4, current: 'running' }))
    expect(outcome.kind).toBe('running')
    expect(outcome.kind === 'running' && outcome.stage?.key).toBe('classification')
  })

  it('knows when polling can stop', () => {
    expect(isFinished(job())).toBe(true)
    expect(isFinished(duplicateJob())).toBe(true)
    expect(isFinished(job({ done: 2, current: 'error' }))).toBe(true)
    expect(isFinished(job({ done: 3, current: 'running' }))).toBe(false)
    expect(isFinished(job({ done: 0 }))).toBe(false)
  })
})

describe('PipelineBar', () => {
  it('shows eleven segments with the status of each stage', () => {
    render(<PipelineBar job={job({ done: 4, current: 'running' })} />)
    const bar = screen.getByRole('progressbar', { name: 'Processing pipeline' })
    expect(bar).toHaveAttribute('aria-valuenow', '4')
    expect(bar).toHaveAttribute('aria-valuemax', '11')
    const statuses = Array.from(bar.children).map((el) => el.getAttribute('data-status'))
    expect(statuses).toEqual(['done', 'done', 'done', 'done', 'running', 'pending', 'pending', 'pending', 'pending', 'pending', 'pending'])
  })
})

describe('PipelineStages', () => {
  it('lists all eleven stages in order with their messages', () => {
    render(<PipelineStages job={job()} />)
    const stages = screen.getAllByTestId('pipeline-stage')
    expect(stages).toHaveLength(11)
    expect(stages.map((s) => s.getAttribute('data-stage'))).toEqual(['source', 'ingestion', 'extraction', 'cleaning', 'classification', 'entities', 'chunking', 'embedding', 'indexing', 'graph', 'available'])
    expect(stages[0]).toHaveTextContent('1. Source connection')
    expect(within(stages[0]).getByText('Source connection finished.')).toBeInTheDocument()
  })

  it('shows the embedding stage as skipped with the reason the backend gave', () => {
    render(<PipelineStages job={job()} />)
    const embedding = screen.getAllByTestId('pipeline-stage')[7]
    expect(embedding).toHaveAttribute('data-status', 'skipped')
    expect(within(embedding).getByText('Skipped')).toBeInTheDocument()
    expect(within(embedding).getByText('Skipped: semantic embeddings not enabled')).toBeInTheDocument()
  })

  it('marks the failing stage and leaves later stages waiting', () => {
    render(<PipelineStages job={job({ done: 2, current: 'error' })} />)
    const stages = screen.getAllByTestId('pipeline-stage')
    expect(stages[2]).toHaveAttribute('data-status', 'error')
    expect(within(stages[2]).getByText('Failed')).toBeInTheDocument()
    expect(within(stages[2]).getByText('The file could not be read.')).toBeInTheDocument()
    expect(stages[3]).toHaveAttribute('data-status', 'pending')
    expect(within(stages[3]).getByText('Waiting')).toBeInTheDocument()
  })

  it('shows the stage that is running', () => {
    render(<PipelineStages job={job({ done: 5, current: 'running' })} />)
    const stages = screen.getAllByTestId('pipeline-stage')
    expect(within(stages[5]).getByText('Running')).toBeInTheDocument()
  })
})

describe('OutcomeLine', () => {
  it('names the current stage while running', () => {
    render(<OutcomeLine job={job({ done: 6, current: 'running' })} />)
    expect(screen.getByText('Stage 7 of 11: Chunking')).toBeInTheDocument()
  })

  it('says a new version superseded the earlier one', () => {
    render(<OutcomeLine job={job({ version: 2 })} />)
    expect(screen.getByText(/Indexed as version 2; the earlier version is now marked superseded/)).toBeInTheDocument()
  })

  it('explains a duplicate in the backend’s words', () => {
    render(<OutcomeLine job={duplicateJob()} />)
    expect(screen.getByText(/Duplicate of "Expense Policy v2": the identical file is already in the knowledge base/)).toBeInTheDocument()
  })

  it('reports the failing stage', () => {
    render(<OutcomeLine job={job({ done: 2, current: 'error' })} />)
    expect(screen.getByText(/Failed at stage 3 \(Text extraction\): The file could not be read\./)).toBeInTheDocument()
  })

  it('says a first version is searchable', () => {
    render(<OutcomeLine job={job()} />)
    expect(screen.getByText('Indexed and searchable')).toBeInTheDocument()
  })
})
