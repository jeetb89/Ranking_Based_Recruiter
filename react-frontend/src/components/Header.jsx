import AppBar from '@mui/material/AppBar'
import Toolbar from '@mui/material/Toolbar'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Typography from '@mui/material/Typography'

export default function Header({ health, page, onPageChange }) {
  const state = !health.ready
    ? 'connecting'
    : health.candidates_loaded > 0
    ? 'ready'
    : 'loading'

  const dotColor = state === 'ready' ? '#10B981' : state === 'loading' ? '#F59E0B' : '#484F58'

  return (
    <AppBar position="static">
      <Toolbar sx={{ minHeight: '48px !important', px: 2.5, gap: 2 }}>
        {/* Logo + name */}
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.25 }}>
          <Box sx={{
            width: 26, height: 26,
            bgcolor: 'primary.main',
            display: 'grid', placeItems: 'center',
            fontFamily: 'monospace', fontSize: 11, fontWeight: 800, color: '#000',
            flexShrink: 0,
          }}>
            R
          </Box>
          <Typography sx={{ fontSize: 13, fontWeight: 700, letterSpacing: '-0.01em' }}>
            Rank Based Recruiter
          </Typography>
        </Box>

        {/* Nav */}
        <Box sx={{ display: 'flex', gap: 0.5, ml: 2.5 }}>
          {[
            { id: 'rank',   label: 'Rank Candidates' },
            { id: 'submit', label: 'Submit Application' },
          ].map(({ id, label }) => (
            <Button
              key={id}
              size="small"
              onClick={() => onPageChange(id)}
              sx={{
                fontSize: 11,
                fontWeight: 500,
                color: page === id ? 'text.primary' : 'text.disabled',
                border: '1px solid',
                borderColor: page === id ? '#30363D' : 'transparent',
                bgcolor: page === id ? '#1C2129' : 'transparent',
                px: 1.75,
                py: 0.5,
                '&:hover': { color: 'text.secondary', bgcolor: 'transparent' },
              }}
            >
              {label}
            </Button>
          ))}
        </Box>

        <Box sx={{ flex: 1 }} />

        {/* Status */}
        <Box
          sx={{
            width: 7, height: 7,
            borderRadius: '50%',
            bgcolor: dotColor,
            flexShrink: 0,
            transition: 'background .3s',
            ...(state === 'loading' && {
              animation: 'pulse 1s infinite',
              '@keyframes pulse': { '0%,100%': { opacity: 0.4 }, '50%': { opacity: 1 } },
            }),
          }}
        />
        <Typography sx={{ fontFamily: 'monospace', fontSize: 10, color: 'text.disabled' }}>
          {state === 'ready'
            ? `${Number(health.candidates_loaded).toLocaleString()} candidates`
            : state === 'loading'
            ? 'loading…'
            : 'connecting…'}
        </Typography>
      </Toolbar>
    </AppBar>
  )
}
