import Box from '@mui/material/Box'
import Typography from '@mui/material/Typography'
import Alert from '@mui/material/Alert'
import Chip from '@mui/material/Chip'
import LinearProgress from '@mui/material/LinearProgress'
import CandidateCard from './CandidateCard'

const STAGE_DEFS = [
  { step: 1, label: 'Fetching candidates' },
  { step: 2, label: 'Hard filter' },
  { step: 3, label: 'Scoring candidates' },
]

export default function ResultsPanel({ results, loading, error, stage, stageStats, onSelect }) {
  return (
    <Box sx={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
      {/* Header */}
      <Box sx={{
        px: 3, py: 1.5,
        borderBottom: '1px solid', borderColor: 'divider',
        display: 'flex', alignItems: 'center', gap: 1.25,
        flexShrink: 0,
      }}>
        <Typography sx={{ fontSize: 13, fontWeight: 600 }}>
          {results ? 'Ranked Candidates' : 'Results'}
        </Typography>
        {results && (
          <Typography sx={{ fontFamily: 'monospace', fontSize: 10, color: 'text.disabled' }}>
            from {Number(results.total_input).toLocaleString()} total
          </Typography>
        )}
        <Box sx={{ flex: 1 }} />
        {results && (
          <Box sx={{ display: 'flex', gap: 0.75, flexWrap: 'wrap' }}>
            <Chip
              label={`${results.returned} ranked`}
              size="small"
              sx={{
                fontFamily: 'monospace', fontSize: 10, height: 22,
                bgcolor: 'rgba(245,158,11,0.08)',
                border: '1px solid rgba(245,158,11,0.35)',
                color: 'primary.main',
              }}
            />
            <Chip
              label={`${Number(results.survivors).toLocaleString()} survived filter`}
              size="small"
              sx={{ fontFamily: 'monospace', fontSize: 10, height: 22, bgcolor: '#1C2129', border: '1px solid #30363D' }}
            />
            <Chip
              label={`${results.elapsed_seconds}s`}
              size="small"
              sx={{ fontFamily: 'monospace', fontSize: 10, height: 22, bgcolor: '#1C2129', border: '1px solid #30363D' }}
            />
          </Box>
        )}
      </Box>

      {/* Body */}
      <Box sx={{ flex: 1, overflowY: 'auto' }}>
        {loading && <ProgressView stage={stage} stageStats={stageStats} />}
        {!loading && error && (
          <Box sx={{ m: 3 }}>
            <Alert severity="error" sx={{ fontFamily: 'monospace', fontSize: 11 }}>
              {error}
            </Alert>
          </Box>
        )}
        {!loading && !error && !results && <EmptyState />}
        {!loading && !error && results && (
          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1, p: 3, pb: 5 }}>
            {(results.results ?? []).map(c => <CandidateCard key={c.candidate_id} candidate={c} onSelect={onSelect} />)}
          </Box>
        )}
      </Box>
    </Box>
  )
}

function ProgressView({ stage, stageStats }) {
  const currentStep = stage?.step ?? 0

  function stageDetail(def) {
    if (def.step === currentStep) {
      // active step — show live total if known
      return stage?.total != null
        ? `${Number(stage.total).toLocaleString()} candidates`
        : '…'
    }
    if (def.step === 2 && stageStats && currentStep > 2) {
      // filter is done — show real survivor count
      return `${Number(stageStats.passed).toLocaleString()} passed`
    }
    if (def.step < currentStep) return 'done'
    return ''
  }

  function dotColor(step) {
    if (step < currentStep) return '#10B981'   // completed — green
    if (step === currentStep) return '#F59E0B' // active — amber
    return '#30363D'                            // pending
  }

  return (
    <Box sx={{
      flex: 1, display: 'flex', flexDirection: 'column',
      alignItems: 'center', justifyContent: 'center',
      gap: 3, p: 5,
    }}>
      <LinearProgress sx={{ width: '100%', maxWidth: 380 }} color="primary" />
      <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1, width: '100%', maxWidth: 380 }}>
        {STAGE_DEFS.map((def) => {
          const isActive   = def.step === currentStep
          const isDone     = def.step < currentStep
          const isPending  = def.step > currentStep
          return (
            <Box key={def.step} sx={{
              display: 'flex', alignItems: 'center', gap: 1.5,
              p: '10px 14px',
              border: '1px solid',
              borderColor: isActive ? 'primary.main' : isDone ? 'rgba(16,185,129,0.4)' : 'divider',
              bgcolor: 'background.paper',
              opacity: isPending ? 0.35 : 1,
              transition: 'all .2s',
            }}>
              <Box sx={{
                width: 8, height: 8, borderRadius: '50%',
                bgcolor: dotColor(def.step),
                flexShrink: 0,
                ...(isActive && {
                  animation: 'pulse 1s infinite',
                  '@keyframes pulse': { '0%,100%': { opacity: 0.4 }, '50%': { opacity: 1 } },
                }),
              }} />
              <Typography sx={{
                fontSize: 12, fontWeight: 500, flex: 1,
                color: isPending ? 'text.disabled' : 'text.primary',
              }}>
                {isDone ? `✓ ${def.label}` : def.label}
              </Typography>
              <Typography sx={{ fontFamily: 'monospace', fontSize: 10, color: isDone ? '#10B981' : 'text.disabled' }}>
                {stageDetail(def)}
              </Typography>
            </Box>
          )
        })}
      </Box>
      <Typography sx={{ fontFamily: 'monospace', fontSize: 11, color: 'text.disabled' }}>
        {stage?.label ?? 'Starting…'}
      </Typography>
    </Box>
  )
}

function EmptyState() {
  return (
    <Box sx={{
      flex: 1, display: 'flex', flexDirection: 'column',
      alignItems: 'center', justifyContent: 'center',
      gap: 1.5, p: 5, textAlign: 'center',
    }}>
      <Typography sx={{ fontSize: 36, opacity: 0.15 }}>◎</Typography>
      <Typography sx={{ fontSize: 15, fontWeight: 600, color: 'text.secondary' }}>
        Configure a role and run
      </Typography>
      <Typography sx={{ fontSize: 12, color: 'text.disabled', maxWidth: 300, lineHeight: 1.6 }}>
        Add skills, experience range, and domain signals, then click{' '}
        <Box component="strong" sx={{ color: 'primary.main' }}>Rank Candidates</Box>.
      </Typography>
    </Box>
  )
}
