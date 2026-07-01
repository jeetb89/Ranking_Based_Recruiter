import { createSlice, createAsyncThunk } from '@reduxjs/toolkit'
import { apiFetch } from '../api'

export const rankCandidates = createAsyncThunk(
  'rank/rankCandidates',
  async (payload, { rejectWithValue }) => {
    const r = await apiFetch('/api/rank', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    if (!r.ok) {
      const e = await r.json()
      return rejectWithValue(e.detail || r.statusText)
    }
    return r.json()
  }
)

const rankSlice = createSlice({
  name: 'rank',
  initialState: {
    results:           null,
    loading:           false,
    error:             null,
    lastJd:            null,
    selectedCandidate: null,
  },
  reducers: {
    setLastJd:            (state, action) => { state.lastJd            = action.payload },
    setSelectedCandidate: (state, action) => { state.selectedCandidate = action.payload },
    clearSelection:       (state)         => { state.selectedCandidate = null },
  },
  extraReducers: (builder) => {
    builder
      .addCase(rankCandidates.pending, (state, action) => {
        state.loading = true
        state.error   = null
        state.results = null
        state.lastJd  = action.meta.arg   // store the payload before the call
        state.selectedCandidate = null
      })
      .addCase(rankCandidates.fulfilled, (state, action) => {
        state.loading = false
        state.results = action.payload
      })
      .addCase(rankCandidates.rejected, (state, action) => {
        state.loading = false
        state.error   = action.payload ?? action.error.message
      })
  },
})

export const { setLastJd, setSelectedCandidate, clearSelection } = rankSlice.actions
export default rankSlice.reducer
