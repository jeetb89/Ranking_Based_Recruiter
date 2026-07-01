import { useEffect } from 'react'
import { useDispatch, useSelector } from 'react-redux'
import Box from '@mui/material/Box'

import { apiFetch } from './api'
import { pollHealth }                          from './store/healthSlice'
import { rankCandidates, setSelectedCandidate, clearSelection } from './store/rankSlice'
import { setPage }                             from './store/uiSlice'

import Header         from './components/Header'
import Sidebar        from './components/Sidebar'
import ResultsPanel   from './components/ResultsPanel'
import CandidateDetail from './components/CandidateDetail'
import SubmitResume   from './components/SubmitResume'

export default function App() {
  const dispatch = useDispatch()

  const health    = useSelector(s => s.health)
  const { results, loading, error, lastJd, stage, stageStats, selectedCandidate } = useSelector(s => s.rank)
  const { page }  = useSelector(s => s.ui)

  // Health poll every 8 s
  useEffect(() => {
    dispatch(pollHealth())
    const id = setInterval(() => dispatch(pollHealth()), 8000)
    return () => clearInterval(id)
  }, [dispatch])

  function handleRank(payload) {
    dispatch(rankCandidates(payload))
  }

  async function handleParseJD(formData) {
    const r = await apiFetch('/api/parse-jd', { method: 'POST', body: formData })
    if (!r.ok) throw new Error('Parse failed')
    return r.json()
  }

  function handlePageChange(p) {
    dispatch(setPage(p))
    dispatch(clearSelection())
  }

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <Header health={health} page={page} onPageChange={handlePageChange} />
      <Box sx={{ flex: 1, display: 'flex', overflow: 'hidden' }}>

        {page === 'rank' && !selectedCandidate && (
          <>
            <Sidebar onRank={handleRank} onParseJD={handleParseJD} loading={loading} />
            <ResultsPanel
              results={results}
              loading={loading}
              error={error}
              stage={stage}
              stageStats={stageStats}
              onSelect={c => dispatch(setSelectedCandidate(c))}
            />
          </>
        )}

        {page === 'rank' && selectedCandidate && (
          <CandidateDetail
            candidate={selectedCandidate}
            jd={lastJd}
            onBack={() => dispatch(clearSelection())}
          />
        )}

        {page === 'submit' && <SubmitResume />}

      </Box>
    </Box>
  )
}
