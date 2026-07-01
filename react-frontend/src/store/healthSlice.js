import { createSlice, createAsyncThunk } from '@reduxjs/toolkit'
import { apiFetch } from '../api'

export const pollHealth = createAsyncThunk('health/poll', async () => {
  const r = await apiFetch('/api/health')
  if (!r.ok) throw new Error('health check failed')
  return r.json()
})

const healthSlice = createSlice({
  name: 'health',
  initialState: { ready: false, source: null, candidates_loaded: 0 },
  reducers: {},
  extraReducers: (builder) => {
    builder
      .addCase(pollHealth.fulfilled, (_, action) => action.payload)
      .addCase(pollHealth.rejected,  () => ({ ready: false, source: null, candidates_loaded: 0 }))
  },
})

export default healthSlice.reducer
