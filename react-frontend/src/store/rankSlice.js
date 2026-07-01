import { createSlice } from '@reduxjs/toolkit'
import { apiFetch } from '../api'

const rankSlice = createSlice({
  name: 'rank',
  initialState: {
    results:           null,
    loading:           false,
    error:             null,
    lastJd:            null,
    stage:             null,   // { step, label, total }
    stageStats:        null,   // { passed, dropped } — arrives after filter completes
    selectedCandidate: null,
  },
  reducers: {
    rankStarted: (state, action) => {
      state.loading    = true
      state.error      = null
      state.results    = null
      state.stage      = null
      state.stageStats = null
      state.lastJd     = action.payload
      state.selectedCandidate = null
    },
    stageUpdate:         (state, action) => { state.stage = action.payload },
    stageStatsUpdate:    (state, action) => { state.stageStats = action.payload },
    rankSucceeded:       (state, action) => { state.loading = false; state.results = action.payload },
    rankFailed:          (state, action) => { state.loading = false; state.error = action.payload },
    setSelectedCandidate:(state, action) => { state.selectedCandidate = action.payload },
    clearSelection:      (state)         => { state.selectedCandidate = null },
  },
})

export const {
  rankStarted, stageUpdate, stageStatsUpdate, rankSucceeded, rankFailed,
  setSelectedCandidate, clearSelection,
} = rankSlice.actions

export function rankCandidates(payload) {
  return async (dispatch) => {
    dispatch(rankStarted(payload))
    try {
      const res = await apiFetch('/api/rank', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (!res.ok) {
        const e = await res.json().catch(() => ({}))
        dispatch(rankFailed(e.detail || res.statusText))
        return
      }
      const reader  = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop()           // keep any incomplete trailing line
        for (const line of lines) {
          if (!line.startsWith('data: ')) continue
          const event = JSON.parse(line.slice(6))
          if      (event.type === 'stage')    dispatch(stageUpdate(event))
          else if (event.type === 'filtered') dispatch(stageStatsUpdate(event))
          else if (event.type === 'done')     dispatch(rankSucceeded(event.payload))
          else if (event.type === 'error')    dispatch(rankFailed(event.detail))
        }
      }
    } catch (e) {
      dispatch(rankFailed(e.message))
    }
  }
}

export default rankSlice.reducer
