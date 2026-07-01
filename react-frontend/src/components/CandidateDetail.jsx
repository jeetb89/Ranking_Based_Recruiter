import { useEffect, useState } from 'react'
import { apiFetch } from '../api'
import Box from '@mui/material/Box'
import Paper from '@mui/material/Paper'
import Typography from '@mui/material/Typography'
import LinearProgress from '@mui/material/LinearProgress'
import Chip from '@mui/material/Chip'
import Button from '@mui/material/Button'
import Divider from '@mui/material/Divider'
import Alert from '@mui/material/Alert'
import ArrowBackIcon from '@mui/icons-material/ArrowBack'

const SUB_SCORES = [
  { key: 'skill_score',       label: 'Skill Match',   color: '#A78BFA', weight: '33%' },
  { key: 'skill_depth_score', label: 'Skill Depth',   color: '#818CF8', weight: '22%' },
  { key: 'experience_score',  label: 'Experience',    color: '#60A5FA', weight: '17%' },
  { key: 'trajectory_score',  label: 'Trajectory',    color: '#34D399', weight: '12%' },
  { key: 'domain_score',      label: 'Domain',        color: '#F59E0B', weight: '6%'  },
  { key: 'quality_score',     label: 'Quality',       color: '#94A3B8', weight: '5%'  },
  { key: 'demand_score',      label: 'Market Demand', color: '#F87171', weight: '5%'  },
  { key: 'behavioral_score',  label: 'Hireability',   color: '#10B981', weight: '×0.8–1.0' },
]

const PROF_COLOR = { expert: '#10B981', advanced: '#A78BFA', intermediate: '#60A5FA', beginner: '#94A3B8' }

function scoreColor(v) {
  if (v >= 70) return '#10B981'
  if (v >= 50) return '#F59E0B'
  return '#484F58'
}

export default function CandidateDetail({ candidate: c, jd, onBack }) {
  const [explanation, setExplanation] = useState(null)
  const [loading,     setLoading]     = useState(true)
  const [error,       setError]       = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    async function fetchExplanation() {
      try {
        const r = await apiFetch('/api/explain', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          signal: controller.signal,
          body: JSON.stringify({
            candidate_id: c.candidate_id,
            rank:  c.rank,
            scores: {
              score:             c.score,
              skill_score:       c.skill_score,
              skill_depth_score: c.skill_depth_score,
              experience_score:  c.experience_score,
              domain_score:      c.domain_score,
              trajectory_score:  c.trajectory_score,
              quality_score:     c.quality_score,
              demand_score:      c.demand_score,
              behavioral_score:  c.behavioral_score,
            },
            jd: jd || {},
          }),
        })
        if (!r.ok) { const e = await r.json(); throw new Error(e.detail || r.statusText) }
        const data = await r.json()
        setExplanation(data.explanation)
      } catch (e) {
        if (e.name === 'AbortError') return
        setError(e.message)
      } finally {
        if (!controller.signal.aborted) setLoading(false)
      }
    }
    fetchExplanation()
    return () => controller.abort()
  }, [c.candidate_id, jd])

  const rankColor = c.rank <= 3 ? '#F59E0B' : c.rank <= 10 ? '#8B949E' : '#484F58'
  const location  = [c.location, c.country].filter(Boolean).join(', ')
  const hasSalary = c.salary_min > 0 || c.salary_max > 0

  return (
    <Box sx={{ flex: 1, overflowY: 'auto', bgcolor: 'background.default', p: 3 }}>
      <Button
        startIcon={<ArrowBackIcon />}
        onClick={onBack}
        sx={{ mb: 2.5, fontSize: 12, color: 'text.secondary', '&:hover': { color: 'text.primary' } }}
      >
        Back to results
      </Button>

      <Box sx={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 2.5, alignItems: 'start' }}>

        {/* ── Left column ── */}
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>

          {/* Identity card */}
          <Paper variant="outlined" sx={{ p: 2.5 }}>
            <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 2, mb: 1.5 }}>
              <Box sx={{
                minWidth: 44, height: 44,
                border: '1px solid', borderColor: rankColor,
                bgcolor: c.rank <= 3 ? 'rgba(245,158,11,0.1)' : 'rgba(139,148,158,0.08)',
                display: 'grid', placeItems: 'center', flexShrink: 0,
              }}>
                <Typography sx={{ fontFamily: 'monospace', fontSize: 14, fontWeight: 800, color: rankColor }}>
                  #{c.rank}
                </Typography>
              </Box>
              <Box sx={{ flex: 1 }}>
                {c.name && (
                  <Typography sx={{ fontSize: 17, fontWeight: 800, mb: 0.1 }}>{c.name}</Typography>
                )}
                <Typography sx={{ fontSize: 13, color: 'text.secondary' }}>
                  {c.title}{c.company ? ` · ${c.company}` : ''}
                </Typography>
                {location && (
                  <Typography sx={{ fontSize: 11, color: 'text.disabled', mt: 0.25 }}>{location}</Typography>
                )}
              </Box>
              <Typography sx={{
                fontFamily: 'monospace', fontSize: 28, fontWeight: 800,
                color: scoreColor(c.score), lineHeight: 1,
              }}>
                {(c.score ?? 0).toFixed(1)}
              </Typography>
            </Box>

            {c.headline && (
              <Typography sx={{ fontSize: 12, color: '#94A3B8', fontStyle: 'italic', lineHeight: 1.6, mb: 1.5, pl: 0.5 }}>
                "{c.headline}"
              </Typography>
            )}

            <Box sx={{ display: 'flex', gap: 0.75, flexWrap: 'wrap' }}>
              <InfoChip label={`${c.yoe}y exp`} />
              <InfoChip
                label={`${c.notice_days}d notice`}
                color={c.notice_days <= 30 ? '#10B981' : null}
              />
              {c.work_mode && <InfoChip label={c.work_mode} />}
              {c.willing_to_relocate && <InfoChip label="can relocate" />}
              {c.open_to_work && <InfoChip label="open to work" color="#10B981" />}
              <InfoChip
                label={(c.trajectory_pattern || 'flat').replace(/_/g, ' ')}
                color="#A78BFA"
              />
            </Box>
          </Paper>

          {/* Contact & availability */}
          <Paper variant="outlined" sx={{ p: 2.5 }}>
            <SectionLabel>Contact & Availability</SectionLabel>
            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.75, mb: 2 }}>
              <SignalRow label="Email verified"   active={c.verified_email} />
              <SignalRow label="Phone verified"   active={c.verified_phone} />
              <SignalRow label="LinkedIn"         active={c.linkedin_connected} />
              {c.github_score >= 0 && (
                <KV label="GitHub activity">
                  <Typography sx={{ fontFamily: 'monospace', fontSize: 12, fontWeight: 700, color: c.github_score >= 60 ? '#10B981' : 'text.secondary' }}>
                    {Math.round(c.github_score)} / 100
                  </Typography>
                </KV>
              )}
            </Box>
            <Divider sx={{ my: 1.5 }} />
            <SectionLabel>Preferences</SectionLabel>
            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.75 }}>
              <KVSimple label="Notice period" value={`${c.notice_days} days`} />
              {hasSalary && (
                <KVSimple label="Salary expectation" value={`₹${c.salary_min}–${c.salary_max} LPA`} />
              )}
              {c.work_mode && <KVSimple label="Work mode" value={c.work_mode} />}
              {c.industry && <KVSimple label="Industry" value={c.industry} />}
              {c.company_size && <KVSimple label="Company size" value={c.company_size} />}
            </Box>
          </Paper>

          {/* Top skills */}
          {c.top_skills?.length > 0 && (
            <Paper variant="outlined" sx={{ p: 2.5 }}>
              <SectionLabel>Top Skills</SectionLabel>
              <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.75 }}>
                {c.top_skills.map((sk, i) => (
                  <Box key={i} sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 1 }}>
                    <Typography sx={{ fontSize: 12 }}>{sk.name}</Typography>
                    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                      {sk.duration_months > 0 && (
                        <Typography sx={{ fontFamily: 'monospace', fontSize: 10, color: 'text.disabled' }}>
                          {sk.duration_months}mo
                        </Typography>
                      )}
                      <Chip
                        label={sk.proficiency}
                        size="small"
                        sx={{
                          height: 18, fontSize: 10, fontFamily: 'monospace',
                          color: PROF_COLOR[sk.proficiency] ?? '#94A3B8',
                          bgcolor: `${PROF_COLOR[sk.proficiency] ?? '#94A3B8'}18`,
                          border: `1px solid ${PROF_COLOR[sk.proficiency] ?? '#94A3B8'}44`,
                        }}
                      />
                    </Box>
                  </Box>
                ))}
              </Box>
            </Paper>
          )}

          {/* Education */}
          {c.education?.length > 0 && (
            <Paper variant="outlined" sx={{ p: 2.5 }}>
              <SectionLabel>Education</SectionLabel>
              <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1.25 }}>
                {c.education.map((e, i) => (
                  <Box key={i}>
                    <Typography sx={{ fontSize: 12, fontWeight: 600 }}>{e.institution}</Typography>
                    <Typography sx={{ fontSize: 11, color: 'text.secondary' }}>
                      {e.degree}{e.field_of_study ? ` · ${e.field_of_study}` : ''}
                    </Typography>
                    <Typography sx={{ fontFamily: 'monospace', fontSize: 10, color: 'text.disabled' }}>
                      {e.start_year}–{e.end_year}
                      {e.grade ? ` · ${e.grade}` : ''}
                      {e.tier ? ` · ${e.tier.replace('_', ' ')}` : ''}
                    </Typography>
                  </Box>
                ))}
              </Box>
            </Paper>
          )}
        </Box>

        {/* ── Right column ── */}
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>

          {/* Score breakdown */}
          <Paper variant="outlined" sx={{ p: 2.5 }}>
            <SectionLabel>Score Breakdown</SectionLabel>
            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1.25 }}>
              {SUB_SCORES.map(({ key, label, color, weight }) => {
                const val = c[key] ?? 0
                return (
                  <Box key={key}>
                    <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 0.5 }}>
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                        <Typography sx={{ fontSize: 12, color: 'text.secondary' }}>{label}</Typography>
                        <Typography sx={{ fontFamily: 'monospace', fontSize: 9, color: 'text.disabled' }}>{weight}</Typography>
                      </Box>
                      <Typography sx={{ fontFamily: 'monospace', fontSize: 12, fontWeight: 700, color: scoreColor(val) }}>
                        {val}
                      </Typography>
                    </Box>
                    <LinearProgress variant="determinate" value={val}
                      sx={{ '& .MuiLinearProgress-bar': { bgcolor: color, opacity: 0.8 } }} />
                  </Box>
                )
              })}
            </Box>
          </Paper>

          {/* Algorithmic summary */}
          {c.reasoning && (
            <Paper variant="outlined" sx={{ p: 2.5 }}>
              <SectionLabel>Algorithmic Summary</SectionLabel>
              <Typography sx={{ fontSize: 12, color: 'text.secondary', lineHeight: 1.7 }}>
                {c.reasoning}
              </Typography>
            </Paper>
          )}

          {/* Career history */}
          {c.career_history?.length > 0 && (
            <Paper variant="outlined" sx={{ p: 2.5 }}>
              <SectionLabel>Career History</SectionLabel>
              <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1.5 }}>
                {c.career_history.map((r, i) => (
                  <Box key={i} sx={{ borderLeft: '2px solid #30363D', pl: 1.5 }}>
                    <Typography sx={{ fontSize: 12, fontWeight: 600 }}>{r.title}</Typography>
                    <Typography sx={{ fontSize: 11, color: 'text.secondary' }}>
                      {r.company}{r.industry ? ` · ${r.industry}` : ''}
                    </Typography>
                    <Typography sx={{ fontFamily: 'monospace', fontSize: 10, color: 'text.disabled', mb: r.description ? 0.5 : 0 }}>
                      {r.start_date} → {r.is_current ? 'present' : (r.end_date || '—')} · {r.duration_months}mo
                    </Typography>
                    {r.description && (
                      <Typography sx={{ fontSize: 11, color: 'text.disabled', lineHeight: 1.6 }}>
                        {r.description.length > 180 ? r.description.slice(0, 180) + '…' : r.description}
                      </Typography>
                    )}
                  </Box>
                ))}
              </Box>
            </Paper>
          )}

          {/* LLM reasoning */}
          <Paper variant="outlined" sx={{ p: 2.5, minHeight: 160 }}>
            <SectionLabel>Candidate Reasoning</SectionLabel>
            {loading && (
              <Box>
                <LinearProgress color="primary" sx={{ mb: 2 }} />
                <Typography sx={{ fontFamily: 'monospace', fontSize: 11, color: 'text.disabled' }}>
                  Analysing candidate fit against the JD…
                </Typography>
              </Box>
            )}
            {error && <Alert severity="error" sx={{ fontSize: 12 }}>{error}</Alert>}
            {explanation && (
              <Typography sx={{ fontSize: 13, color: 'text.primary', lineHeight: 1.8 }}>
                {explanation}
              </Typography>
            )}
          </Paper>

          {/* JD context */}
          {jd && (
            <Paper variant="outlined" sx={{ p: 2.5 }}>
              <SectionLabel>JD Context</SectionLabel>
              <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
                <KVSimple label="Role"       value={jd.title} />
                <KVSimple label="Experience" value={`${jd.min_years}–${jd.max_years} years`} />
                <KVSimple label="Max notice" value={`${jd.max_notice_days} days`} />
                <Divider sx={{ my: 0.5 }} />
                <Typography sx={{ fontSize: 10, color: 'text.disabled', fontFamily: 'monospace', mb: 0.5 }}>MUST-HAVE</Typography>
                <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5 }}>
                  {(jd.must_have_skills || []).map(s => (
                    <Chip key={s} label={s} size="small" sx={{
                      height: 20, fontSize: 10, fontFamily: 'monospace',
                      bgcolor: 'rgba(167,139,250,0.1)', border: '1px solid rgba(167,139,250,0.25)', color: '#A78BFA',
                    }} />
                  ))}
                </Box>
                {(jd.nice_to_have_skills || []).length > 0 && (
                  <>
                    <Typography sx={{ fontSize: 10, color: 'text.disabled', fontFamily: 'monospace', mt: 0.5, mb: 0.5 }}>NICE-TO-HAVE</Typography>
                    <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5 }}>
                      {jd.nice_to_have_skills.map(s => (
                        <Chip key={s} label={s} size="small" sx={{
                          height: 20, fontSize: 10, fontFamily: 'monospace',
                          bgcolor: 'rgba(96,165,250,0.1)', border: '1px solid rgba(96,165,250,0.25)', color: '#60A5FA',
                        }} />
                      ))}
                    </Box>
                  </>
                )}
              </Box>
            </Paper>
          )}
        </Box>
      </Box>
    </Box>
  )
}

// ── Shared helpers ─────────────────────────────────────────────

function SectionLabel({ children }) {
  return (
    <Typography sx={{
      fontFamily: 'monospace', fontSize: 10, textTransform: 'uppercase',
      letterSpacing: '0.08em', color: 'text.disabled', mb: 1.5,
    }}>
      {children}
    </Typography>
  )
}

function InfoChip({ label, color }) {
  return (
    <Chip label={label} size="small" sx={{
      height: 20, fontSize: 10, fontFamily: 'monospace',
      bgcolor: color ? `${color}18` : '#1C2129',
      border: `1px solid ${color ? `${color}55` : '#30363D'}`,
      color: color ?? 'text.secondary',
    }} />
  )
}

function SignalRow({ label, active }) {
  return (
    <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
      <Typography sx={{ fontSize: 12, color: 'text.disabled' }}>{label}</Typography>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.75 }}>
        <Box sx={{ width: 7, height: 7, borderRadius: '50%', bgcolor: active ? '#10B981' : '#30363D' }} />
        <Typography sx={{ fontFamily: 'monospace', fontSize: 11, color: active ? '#10B981' : '#484F58' }}>
          {active ? 'verified' : 'not verified'}
        </Typography>
      </Box>
    </Box>
  )
}

function KVSimple({ label, value }) {
  return (
    <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 2 }}>
      <Typography sx={{ fontSize: 12, color: 'text.disabled', flexShrink: 0 }}>{label}</Typography>
      <Typography sx={{ fontSize: 12, textAlign: 'right' }}>{value || '—'}</Typography>
    </Box>
  )
}

function KV({ label, children }) {
  return (
    <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 2 }}>
      <Typography sx={{ fontSize: 12, color: 'text.disabled', flexShrink: 0 }}>{label}</Typography>
      {children}
    </Box>
  )
}
