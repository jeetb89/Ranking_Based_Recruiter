import Paper from '@mui/material/Paper'
import Box from '@mui/material/Box'
import Typography from '@mui/material/Typography'
import Chip from '@mui/material/Chip'

function scoreColor(v) {
  if (v >= 70) return '#10B981'
  if (v >= 50) return '#F59E0B'
  return '#484F58'
}

function Tag({ label, color, bg, border }) {
  return (
    <Chip
      label={label}
      size="small"
      sx={{
        height: 20, fontSize: 10, fontFamily: 'monospace',
        bgcolor: bg  ?? '#1C2129',
        border: `1px solid ${border ?? '#30363D'}`,
        color:  color ?? 'text.secondary',
      }}
    />
  )
}

export default function CandidateCard({ candidate: c, onSelect }) {
  const rankColor = c.rank <= 3 ? '#F59E0B' : c.rank <= 10 ? '#8B949E' : '#484F58'
  const rankBg    = c.rank <= 3 ? 'rgba(245,158,11,0.12)' : 'rgba(139,148,158,0.08)'
  const location  = [c.location, c.country].filter(Boolean).join(', ')
  const hasSalary = c.salary_min > 0 || c.salary_max > 0

  return (
    <Paper
      variant="outlined"
      onClick={() => onSelect(c)}
      sx={{
        bgcolor: 'background.paper',
        overflow: 'hidden',
        cursor: 'pointer',
        transition: 'border-color .15s',
        '&:hover': { borderColor: '#484F58' },
      }}
    >
      {/* Header row: rank + name + score */}
      <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1.5, px: 2, pt: 1.5, pb: 1 }}>
        {/* Rank badge */}
        <Box sx={{
          minWidth: 36, height: 36,
          border: '1px solid', borderColor: rankColor, bgcolor: rankBg,
          display: 'grid', placeItems: 'center', flexShrink: 0,
        }}>
          <Typography sx={{ fontFamily: 'monospace', fontSize: 12, fontWeight: 800, color: rankColor }}>
            {c.rank}
          </Typography>
        </Box>

        {/* Name + title + location */}
        <Box sx={{ flex: 1, minWidth: 0 }}>
          {c.name && (
            <Typography sx={{ fontSize: 13, fontWeight: 700, mb: 0.1, lineHeight: 1.3 }}>
              {c.name}
            </Typography>
          )}
          <Typography sx={{ fontSize: 11, color: 'text.secondary', lineHeight: 1.4 }}>
            {c.title}{c.company ? ` · ${c.company}` : ''}
          </Typography>
          {location && (
            <Typography sx={{ fontSize: 10, color: 'text.disabled', mt: 0.25 }}>
              {location}
            </Typography>
          )}
        </Box>

        {/* Score */}
        <Box sx={{ textAlign: 'right', flexShrink: 0 }}>
          <Typography sx={{
            fontSize: 22, fontWeight: 800, lineHeight: 1,
            color: scoreColor(c.score), fontFamily: 'monospace',
          }}>
            {(c.score ?? 0).toFixed(1)}
          </Typography>
          <Typography sx={{ fontSize: 9, color: 'text.disabled', fontFamily: 'monospace', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
            score
          </Typography>
        </Box>
      </Box>

      {/* Headline */}
      {c.headline && (
        <Typography sx={{ fontSize: 11, color: 'text.secondary', lineHeight: 1.5, px: 2, pb: 1, fontStyle: 'italic' }} noWrap>
          {c.headline}
        </Typography>
      )}

      {/* Signal chips */}
      <Box sx={{ display: 'flex', gap: 0.75, flexWrap: 'wrap', px: 2, pb: 1.25 }}>
        <Tag label={`${c.yoe}y exp`} />
        <Tag
          label={`${c.notice_days}d notice`}
          color={c.notice_days <= 30 ? '#10B981' : undefined}
          bg={c.notice_days <= 30 ? 'rgba(16,185,129,0.1)' : undefined}
          border={c.notice_days <= 30 ? 'rgba(16,185,129,0.35)' : undefined}
        />
        {c.work_mode && <Tag label={c.work_mode} />}
        {hasSalary && (
          <Tag label={`₹${c.salary_min}–${c.salary_max} LPA`} color="#60A5FA" bg="rgba(96,165,250,0.08)" border="rgba(96,165,250,0.25)" />
        )}
        {c.open_to_work && (
          <Tag label="open to work" color="#10B981" bg="rgba(16,185,129,0.1)" border="rgba(16,185,129,0.35)" />
        )}
        {c.willing_to_relocate && <Tag label="can relocate" />}
        {c.n_retrieval_adv > 0 && (
          <Tag label={`${c.n_retrieval_adv} IR skills`} color="#A78BFA" bg="rgba(167,139,250,0.08)" border="rgba(167,139,250,0.25)" />
        )}
      </Box>

      {/* Contact signals */}
      <Box sx={{
        px: 2, py: 0.75,
        borderTop: '1px solid', borderColor: 'divider',
        display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        bgcolor: '#1C2129',
      }}>
        <Box sx={{ display: 'flex', gap: 1.5, alignItems: 'center' }}>
          <Typography sx={{ fontFamily: 'monospace', fontSize: 10, color: 'text.disabled' }}>
            {c.candidate_id}
          </Typography>
          <Box sx={{ display: 'flex', gap: 1 }}>
            <ContactDot label="Email" active={c.verified_email} />
            <ContactDot label="Phone" active={c.verified_phone} />
            <ContactDot label="LinkedIn" active={c.linkedin_connected} />
            {c.github_score >= 0 && (
              <Typography sx={{ fontFamily: 'monospace', fontSize: 10, color: c.github_score >= 60 ? '#10B981' : 'text.disabled' }}>
                GH {Math.round(c.github_score)}
              </Typography>
            )}
          </Box>
        </Box>
        <Typography sx={{ fontFamily: 'monospace', fontSize: 9, color: 'text.disabled', opacity: 0.6 }}>
          click for analysis →
        </Typography>
      </Box>
    </Paper>
  )
}

function ContactDot({ label, active }) {
  return (
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.4 }}>
      <Box sx={{
        width: 6, height: 6, borderRadius: '50%',
        bgcolor: active ? '#10B981' : '#30363D',
      }} />
      <Typography sx={{ fontFamily: 'monospace', fontSize: 10, color: active ? '#10B981' : 'text.disabled' }}>
        {label}
      </Typography>
    </Box>
  )
}
