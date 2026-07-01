import { useState } from 'react'
import { apiFetch } from '../api'
import Box from '@mui/material/Box'
import Paper from '@mui/material/Paper'
import Stepper from '@mui/material/Stepper'
import Step from '@mui/material/Step'
import StepLabel from '@mui/material/StepLabel'
import Typography from '@mui/material/Typography'
import TextField from '@mui/material/TextField'
import FormControl from '@mui/material/FormControl'
import InputLabel from '@mui/material/InputLabel'
import Select from '@mui/material/Select'
import MenuItem from '@mui/material/MenuItem'
import FormControlLabel from '@mui/material/FormControlLabel'
import Checkbox from '@mui/material/Checkbox'
import Button from '@mui/material/Button'
import Divider from '@mui/material/Divider'
import Alert from '@mui/material/Alert'
import Chip from '@mui/material/Chip'
import LinearProgress from '@mui/material/LinearProgress'
import IconButton from '@mui/material/IconButton'
import DeleteIcon from '@mui/icons-material/Delete'
import AddIcon from '@mui/icons-material/Add'

const STEPS = ['Profile', 'Skills', 'Career', 'Education', 'Preferences', 'Review']

const PROFICIENCY_OPTS = ['beginner', 'intermediate', 'advanced', 'expert']
const INDUSTRY_OPTS = [
  'Software', 'Fintech', 'E-Commerce', 'SaaS', 'AI/ML', 'Conversational AI',
  'EdTech', 'HealthTech', 'AdTech', 'Gaming', 'Media', 'Logistics',
  'IT Services', 'Consulting', 'Banking', 'Insurance Tech', 'HRTech',
  'Food Delivery', 'Transportation', 'Internet', 'Other',
]
const WORK_MODE_OPTS = ['remote', 'hybrid', 'onsite']
const LANG_PROF_OPTS = ['basic', 'conversational', 'professional', 'native']
const EDU_TIER_OPTS  = ['tier_1', 'tier_2', 'tier_3']
const COMPANY_SIZES  = ['1-10','11-50','51-200','201-500','501-1000','1001-5000','5001-10000','10001+']

const emptySkill    = () => ({ name: '', proficiency: 'intermediate', endorsements: 0, duration_months: 0 })
const emptyRole     = () => ({ company: '', title: '', start_date: '', end_date: '', duration_months: 0, is_current: false, industry: '', company_size: '', description: '' })
const emptyEdu      = () => ({ institution: '', degree: '', field_of_study: '', start_year: '', end_year: '', grade: '', tier: 'tier_2' })
const emptyCert     = () => ({ name: '', issuer: '', year: '' })
const emptyLanguage = () => ({ language: '', proficiency: 'professional' })

function initForm() {
  return {
    profile: {
      anonymized_name: '', headline: '', summary: '',
      location: '', country: 'India',
      years_of_experience: '', current_title: '',
      current_company: '', current_company_size: '', current_industry: '',
    },
    skills:         [emptySkill()],
    career_history: [emptyRole()],
    education:      [emptyEdu()],
    certifications: [],
    languages:      [{ language: 'English', proficiency: 'professional' }],
    redrob_signals: {
      open_to_work_flag: true,
      notice_period_days: 60,
      expected_salary_range_inr_lpa: { min: '', max: '' },
      preferred_work_mode: 'hybrid',
      willing_to_relocate: false,
      github_activity_score: '',
      linkedin_connected: false,
    },
  }
}

export default function SubmitResume() {
  const [step,       setStep]       = useState(0)
  const [form,       setForm]       = useState(initForm())
  const [submitting, setSubmitting] = useState(false)
  const [result,     setResult]     = useState(null)
  const [error,      setError]      = useState(null)
  const [stepErrors, setStepErrors] = useState({})

  function validateStep(s) {
    const errs = {}
    if (s === 0) {
      const p = form.profile
      if (!p.current_title.trim())       errs.current_title       = 'Required'
      if (!String(p.years_of_experience).trim() || Number(p.years_of_experience) < 0)
                                          errs.years_of_experience = 'Required'
      if (!p.country.trim())              errs.country             = 'Required'
    }
    if (s === 1) {
      const hasNamed = form.skills.some(sk => sk.name.trim())
      if (!hasNamed) errs.skills = 'Add at least one skill with a name'
    }
    if (s === 2) {
      const hasRole = form.career_history.some(r => r.company.trim())
      if (!hasRole) errs.career = 'Add at least one role with a company name'
    }
    setStepErrors(errs)
    return Object.keys(errs).length === 0
  }

  function handleNext() {
    if (validateStep(step)) setStep(s => s + 1)
  }

  function setProfile(key, val) {
    setForm(f => ({ ...f, profile: { ...f.profile, [key]: val } }))
    if (stepErrors[key]) setStepErrors(e => { const n = { ...e }; delete n[key]; return n })
  }
  function setSignals(key, val) {
    setForm(f => ({ ...f, redrob_signals: { ...f.redrob_signals, [key]: val } }))
  }
  function setSalary(key, val) {
    setForm(f => ({
      ...f,
      redrob_signals: {
        ...f.redrob_signals,
        expected_salary_range_inr_lpa: { ...f.redrob_signals.expected_salary_range_inr_lpa, [key]: val },
      },
    }))
  }
  function updateItem(section, idx, key, val) {
    setForm(f => {
      const arr = [...f[section]]
      arr[idx] = { ...arr[idx], [key]: val }
      return { ...f, [section]: arr }
    })
    // Clear the section-level error as soon as the user edits a field
    const errKey = section === 'skills' ? 'skills' : section === 'career_history' ? 'career' : null
    if (errKey && stepErrors[errKey]) setStepErrors(e => { const n = { ...e }; delete n[errKey]; return n })
  }
  function addItem(section, empty) {
    setForm(f => ({ ...f, [section]: [...f[section], empty()] }))
  }
  function removeItem(section, idx) {
    setForm(f => ({ ...f, [section]: f[section].filter((_, i) => i !== idx) }))
  }

  async function handleSubmit() {
    setSubmitting(true)
    setError(null)
    try {
      const payload = {
        ...form,
        profile: { ...form.profile, years_of_experience: parseFloat(form.profile.years_of_experience) || 0 },
        skills: form.skills.filter(s => s.name.trim()).map(s => ({ ...s, endorsements: Number(s.endorsements), duration_months: Number(s.duration_months) })),
        career_history: form.career_history.filter(r => r.company.trim()).map(r => ({ ...r, duration_months: Number(r.duration_months) })),
        education: form.education.filter(e => e.institution.trim()),
        certifications: form.certifications.filter(c => c.name.trim()),
        languages: form.languages.filter(l => l.language.trim()),
        redrob_signals: {
          ...form.redrob_signals,
          notice_period_days: Number(form.redrob_signals.notice_period_days),
          github_activity_score: form.redrob_signals.github_activity_score === '' ? -1 : Number(form.redrob_signals.github_activity_score),
          expected_salary_range_inr_lpa: {
            min: Number(form.redrob_signals.expected_salary_range_inr_lpa.min) || 0,
            max: Number(form.redrob_signals.expected_salary_range_inr_lpa.max) || 0,
          },
        },
      }
      const r = await apiFetch('/api/candidates', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (!r.ok) { const e = await r.json(); throw new Error(e.detail || r.statusText) }
      setResult(await r.json())
    } catch (e) {
      setError(e.message)
    } finally {
      setSubmitting(false)
    }
  }

  if (result) return (
    <SuccessScreen result={result} onReset={() => { setResult(null); setForm(initForm()); setStep(0) }} />
  )

  return (
    <Box sx={{ flex: 1, overflowY: 'auto', bgcolor: 'background.default', p: { xs: 2, sm: 4 } }}>
      <Box sx={{ maxWidth: 800, mx: 'auto', display: 'flex', flexDirection: 'column', gap: 0 }}>

        {/* Stepper */}
        <Paper variant="outlined" sx={{ px: 4, pt: 3, pb: 2, mb: 0, borderBottom: 'none', borderBottomLeftRadius: 0, borderBottomRightRadius: 0 }}>
          <Stepper activeStep={step} alternativeLabel>
            {STEPS.map(label => (
              <Step key={label}>
                <StepLabel>{label}</StepLabel>
              </Step>
            ))}
          </Stepper>
        </Paper>

        {/* Step body */}
        <Paper variant="outlined" sx={{ px: 4, py: 3, borderTop: 'none', borderRadius: 0 }}>
          {step === 0 && <StepProfile form={form} setProfile={setProfile} errors={stepErrors} />}
          {step === 1 && <StepSkills  form={form} updateItem={updateItem} addItem={addItem} removeItem={removeItem} errors={stepErrors} />}
          {step === 2 && <StepCareer  form={form} updateItem={updateItem} addItem={addItem} removeItem={removeItem} errors={stepErrors} />}
          {step === 3 && <StepEducation form={form} updateItem={updateItem} addItem={addItem} removeItem={removeItem} />}
          {step === 4 && <StepPreferences form={form} setSignals={setSignals} setSalary={setSalary} updateItem={updateItem} addItem={addItem} removeItem={removeItem} />}
          {step === 5 && <StepReview form={form} />}
        </Paper>

        {/* Error */}
        {error && (
          <Alert severity="error" sx={{ borderRadius: 0, borderTop: 'none', fontSize: 12 }}>{error}</Alert>
        )}

        {/* Nav */}
        <Paper variant="outlined" sx={{
          px: 4, py: 2,
          borderTop: 'none', borderTopLeftRadius: 0, borderTopRightRadius: 0,
          display: 'flex', alignItems: 'center', gap: 2,
        }}>
          <Button
            variant="outlined"
            onClick={() => setStep(s => s - 1)}
            disabled={step === 0}
            sx={{ minWidth: 90 }}
          >
            ← Back
          </Button>
          <Typography sx={{ fontFamily: 'monospace', fontSize: 11, color: 'text.disabled', flex: 1, textAlign: 'center' }}>
            Step {step + 1} of {STEPS.length} — {STEPS[step]}
          </Typography>
          {step < STEPS.length - 1 ? (
            <Button variant="contained" onClick={handleNext} sx={{ minWidth: 90 }}>
              Next →
            </Button>
          ) : (
            <Button
              variant="contained"
              color="success"
              onClick={handleSubmit}
              disabled={submitting}
              sx={{ minWidth: 120 }}
            >
              {submitting ? 'Submitting…' : '✓ Submit'}
            </Button>
          )}
        </Paper>
      </Box>
    </Box>
  )
}

// ── Step 1: Profile ────────────────────────────────────────────
function StepProfile({ form, setProfile, errors = {} }) {
  const p = form.profile
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
      <SectionHead title="Basic Profile" sub="Fields marked * are required to submit" />

      <FieldGroup label="Identity">
        <Row2>
          <TextField label="Anonymized Name" value={p.anonymized_name} onChange={e => setProfile('anonymized_name', e.target.value)} placeholder="Arjun Sharma" fullWidth />
          <TextField
            label="Current Title *" value={p.current_title}
            onChange={e => setProfile('current_title', e.target.value)}
            placeholder="Senior AI Engineer" fullWidth
            error={!!errors.current_title} helperText={errors.current_title}
          />
        </Row2>
        <Row2>
          <TextField
            label="Years of Experience *" type="number" value={p.years_of_experience}
            inputProps={{ min: 0, max: 50, step: 0.5 }}
            onChange={e => setProfile('years_of_experience', e.target.value)} fullWidth
            error={!!errors.years_of_experience} helperText={errors.years_of_experience}
          />
          <Row2>
            <TextField label="Location" value={p.location} onChange={e => setProfile('location', e.target.value)} placeholder="Pune" fullWidth />
            <TextField
              label="Country *" value={p.country}
              onChange={e => setProfile('country', e.target.value)}
              placeholder="India" fullWidth
              error={!!errors.country} helperText={errors.country}
            />
          </Row2>
        </Row2>
      </FieldGroup>

      <FieldGroup label="Current Role">
        <Row2>
          <TextField label="Company" value={p.current_company} onChange={e => setProfile('current_company', e.target.value)} placeholder="Acme AI" fullWidth />
          <SF label="Company Size" value={p.current_company_size} onChange={v => setProfile('current_company_size', v)}>
            {COMPANY_SIZES.map(o => <MenuItem key={o} value={o}>{o}</MenuItem>)}
          </SF>
        </Row2>
        <SF label="Industry" value={p.current_industry} onChange={v => setProfile('current_industry', v)}>
          {INDUSTRY_OPTS.map(o => <MenuItem key={o} value={o}>{o}</MenuItem>)}
        </SF>
      </FieldGroup>

      <FieldGroup label="Professional Summary">
        <TextField label="Headline" value={p.headline} onChange={e => setProfile('headline', e.target.value)} placeholder="Senior AI Engineer | Embeddings · Retrieval · LLMs" fullWidth />
        <TextField label="Summary" multiline rows={4} value={p.summary} onChange={e => setProfile('summary', e.target.value)} placeholder="Describe your background, expertise, and what you're looking for…" fullWidth />
      </FieldGroup>
    </Box>
  )
}

// ── Step 2: Skills ─────────────────────────────────────────────
function StepSkills({ form, updateItem, addItem, removeItem, errors = {} }) {
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
      <SectionHead title="Skills *" sub="At least one named skill is required" />
      {errors.skills && (
        <Alert severity="error" icon={false} sx={{ fontSize: 11, py: 0.75 }}>{errors.skills}</Alert>
      )}
      <Alert severity="info" icon={false} sx={{ fontSize: 11, py: 0.75 }}>
        Proficiency level and months used directly affect your ranking score.
      </Alert>
      {form.skills.map((sk, i) => (
        <ArrayCard key={i} label={`Skill ${i + 1}`} onRemove={form.skills.length > 1 ? () => removeItem('skills', i) : null}>
          <Row2>
            <TextField label="Skill Name *" value={sk.name} onChange={e => updateItem('skills', i, 'name', e.target.value)} placeholder="Semantic Search" fullWidth />
            <SF label="Proficiency" value={sk.proficiency} onChange={v => updateItem('skills', i, 'proficiency', v)}>
              {PROFICIENCY_OPTS.map(o => <MenuItem key={o} value={o}>{o}</MenuItem>)}
            </SF>
          </Row2>
          <Row2>
            <TextField label="Months Used" type="number" value={sk.duration_months} inputProps={{ min: 0 }} onChange={e => updateItem('skills', i, 'duration_months', e.target.value)} fullWidth />
            <TextField label="Endorsements" type="number" value={sk.endorsements} inputProps={{ min: 0 }} onChange={e => updateItem('skills', i, 'endorsements', e.target.value)} fullWidth />
          </Row2>
        </ArrayCard>
      ))}
      <AddBtn onClick={() => addItem('skills', emptySkill)}>Add Skill</AddBtn>
    </Box>
  )
}

// ── Step 3: Career ─────────────────────────────────────────────
function StepCareer({ form, updateItem, addItem, removeItem, errors = {} }) {
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
      <SectionHead title="Career History *" sub="At least one role with a company name is required" />
      {errors.career && (
        <Alert severity="error" icon={false} sx={{ fontSize: 11, py: 0.75 }}>{errors.career}</Alert>
      )}
      {form.career_history.map((role, i) => (
        <ArrayCard key={i} label={`Role ${i + 1}`} onRemove={form.career_history.length > 1 ? () => removeItem('career_history', i) : null}>
          <Row2>
            <TextField label="Company *" value={role.company} onChange={e => updateItem('career_history', i, 'company', e.target.value)} fullWidth />
            <TextField label="Title *" value={role.title} onChange={e => updateItem('career_history', i, 'title', e.target.value)} fullWidth />
          </Row2>
          <Row2>
            <TextField label="Start Date" type="date" value={role.start_date} onChange={e => updateItem('career_history', i, 'start_date', e.target.value)} fullWidth InputLabelProps={{ shrink: true }} />
            <TextField label="End Date" type="date" value={role.end_date} disabled={role.is_current} onChange={e => updateItem('career_history', i, 'end_date', e.target.value)} fullWidth InputLabelProps={{ shrink: true }} />
          </Row2>
          <Row2>
            <TextField label="Duration (months)" type="number" value={role.duration_months} inputProps={{ min: 0 }} onChange={e => updateItem('career_history', i, 'duration_months', e.target.value)} fullWidth />
            <SF label="Industry" value={role.industry} onChange={v => updateItem('career_history', i, 'industry', v)}>
              {INDUSTRY_OPTS.map(o => <MenuItem key={o} value={o}>{o}</MenuItem>)}
            </SF>
          </Row2>
          <Row2>
            <SF label="Company Size" value={role.company_size} onChange={v => updateItem('career_history', i, 'company_size', v)}>
              {COMPANY_SIZES.map(o => <MenuItem key={o} value={o}>{o}</MenuItem>)}
            </SF>
            <Box sx={{ display: 'flex', alignItems: 'center' }}>
              <FormControlLabel
                control={<Checkbox size="small" checked={role.is_current} onChange={e => updateItem('career_history', i, 'is_current', e.target.checked)} />}
                label="Current role"
                sx={{ '& .MuiFormControlLabel-label': { fontSize: 13 } }}
              />
            </Box>
          </Row2>
          <TextField label="Description" multiline rows={3} value={role.description} onChange={e => updateItem('career_history', i, 'description', e.target.value)} placeholder="Key responsibilities and contributions…" fullWidth />
        </ArrayCard>
      ))}
      <AddBtn onClick={() => addItem('career_history', emptyRole)}>Add Role</AddBtn>
    </Box>
  )
}

// ── Step 4: Education ──────────────────────────────────────────
function StepEducation({ form, updateItem, addItem, removeItem }) {
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
      <SectionHead title="Education" />
      {form.education.map((edu, i) => (
        <ArrayCard key={i} label={`Degree ${i + 1}`} onRemove={form.education.length > 1 ? () => removeItem('education', i) : null}>
          <Row2>
            <TextField label="Institution *" value={edu.institution} onChange={e => updateItem('education', i, 'institution', e.target.value)} placeholder="IIT Bombay" fullWidth />
            <TextField label="Degree" value={edu.degree} onChange={e => updateItem('education', i, 'degree', e.target.value)} placeholder="B.Tech / M.Tech / PhD" fullWidth />
          </Row2>
          <Row2>
            <TextField label="Field of Study" value={edu.field_of_study} onChange={e => updateItem('education', i, 'field_of_study', e.target.value)} placeholder="Computer Science" fullWidth />
            <TextField label="Grade / CGPA" value={edu.grade} onChange={e => updateItem('education', i, 'grade', e.target.value)} placeholder="8.5 CGPA" fullWidth />
          </Row2>
          <Row2>
            <TextField label="Start Year" type="number" value={edu.start_year} inputProps={{ min: 1970, max: 2030 }} onChange={e => updateItem('education', i, 'start_year', e.target.value)} fullWidth />
            <TextField label="End Year" type="number" value={edu.end_year} inputProps={{ min: 1970, max: 2030 }} onChange={e => updateItem('education', i, 'end_year', e.target.value)} fullWidth />
          </Row2>
          <SF label="Institution Tier" value={edu.tier} onChange={v => updateItem('education', i, 'tier', v)}>
            {EDU_TIER_OPTS.map(o => <MenuItem key={o} value={o}>{o.replace('_', ' ')}</MenuItem>)}
          </SF>
        </ArrayCard>
      ))}
      <AddBtn onClick={() => addItem('education', emptyEdu)}>Add Degree</AddBtn>

      <Divider sx={{ my: 1 }} />
      <SectionHead title="Certifications" sub="Optional" />
      {form.certifications.map((c, i) => (
        <ArrayCard key={i} label={`Cert ${i + 1}`} onRemove={() => removeItem('certifications', i)}>
          <Row2>
            <TextField label="Name" value={c.name} onChange={e => updateItem('certifications', i, 'name', e.target.value)} fullWidth />
            <TextField label="Issuer" value={c.issuer} onChange={e => updateItem('certifications', i, 'issuer', e.target.value)} fullWidth />
          </Row2>
          <TextField label="Year" type="number" value={c.year} inputProps={{ min: 2000, max: 2030 }} onChange={e => updateItem('certifications', i, 'year', e.target.value)} sx={{ width: 140 }} />
        </ArrayCard>
      ))}
      <AddBtn onClick={() => addItem('certifications', emptyCert)}>Add Certification</AddBtn>
    </Box>
  )
}

// ── Step 5: Preferences ────────────────────────────────────────
function StepPreferences({ form, setSignals, setSalary, updateItem, addItem, removeItem }) {
  const rs = form.redrob_signals
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
      <SectionHead title="Job Preferences" sub="Used in hireability scoring" />

      <FieldGroup label="Availability">
        <Row2>
          <TextField label="Notice Period (days)" type="number" value={rs.notice_period_days} inputProps={{ min: 0, max: 365 }} onChange={e => setSignals('notice_period_days', e.target.value)} fullWidth />
          <SF label="Preferred Work Mode" value={rs.preferred_work_mode} onChange={v => setSignals('preferred_work_mode', v)}>
            {WORK_MODE_OPTS.map(o => <MenuItem key={o} value={o}>{o}</MenuItem>)}
          </SF>
        </Row2>
      </FieldGroup>

      <FieldGroup label="Salary Expectation (LPA)">
        <Row2>
          <TextField label="Min" type="number" value={rs.expected_salary_range_inr_lpa.min} onChange={e => setSalary('min', e.target.value)} placeholder="20" fullWidth />
          <TextField label="Max" type="number" value={rs.expected_salary_range_inr_lpa.max} onChange={e => setSalary('max', e.target.value)} placeholder="40" fullWidth />
        </Row2>
      </FieldGroup>

      <FieldGroup label="Signals">
        <TextField label="GitHub Activity Score (0–100)" type="number" value={rs.github_activity_score} inputProps={{ min: 0, max: 100 }} placeholder="Leave blank if no GitHub" onChange={e => setSignals('github_activity_score', e.target.value)} sx={{ width: '50%' }} />
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.5, mt: 0.5 }}>
          {[
            ['open_to_work_flag',   'Open to work (visible to recruiters)'],
            ['willing_to_relocate', 'Willing to relocate'],
            ['linkedin_connected',  'LinkedIn connected'],
          ].map(([key, label]) => (
            <FormControlLabel
              key={key}
              control={<Checkbox size="small" checked={rs[key]} onChange={e => setSignals(key, e.target.checked)} />}
              label={label}
              sx={{ mx: 0, '& .MuiFormControlLabel-label': { fontSize: 13 } }}
            />
          ))}
        </Box>
      </FieldGroup>

      <Divider sx={{ my: 0.5 }} />
      <SectionHead title="Languages" />
      {form.languages.map((l, i) => (
        <ArrayCard key={i} label={`Language ${i + 1}`} onRemove={form.languages.length > 1 ? () => removeItem('languages', i) : null}>
          <Row2>
            <TextField label="Language" value={l.language} onChange={e => updateItem('languages', i, 'language', e.target.value)} fullWidth />
            <SF label="Proficiency" value={l.proficiency} onChange={v => updateItem('languages', i, 'proficiency', v)}>
              {LANG_PROF_OPTS.map(o => <MenuItem key={o} value={o}>{o}</MenuItem>)}
            </SF>
          </Row2>
        </ArrayCard>
      ))}
      <AddBtn onClick={() => addItem('languages', emptyLanguage)}>Add Language</AddBtn>
    </Box>
  )
}

// ── Step 6: Review ─────────────────────────────────────────────
function StepReview({ form }) {
  const p  = form.profile
  const rs = form.redrob_signals
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
      <SectionHead title="Review & Submit" sub="Confirm before submitting" />

      <ReviewSection title="Profile">
        <KV label="Name"       value={p.anonymized_name} />
        <KV label="Title"      value={p.current_title} />
        <KV label="Company"    value={p.current_company} />
        <KV label="Industry"   value={p.current_industry} />
        <KV label="Location"   value={[p.location, p.country].filter(Boolean).join(', ')} />
        <KV label="Experience" value={p.years_of_experience ? `${p.years_of_experience} years` : '—'} />
      </ReviewSection>

      <ReviewSection title={`Skills (${form.skills.filter(s => s.name).length})`}>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
          {form.skills.filter(s => s.name).map((sk, i) => (
            <Chip key={i} label={`${sk.name} · ${sk.proficiency}`} size="small" sx={{
              height: 24, fontSize: 11, fontFamily: 'monospace',
              bgcolor: 'rgba(167,139,250,0.1)', border: '1px solid rgba(167,139,250,0.25)', color: '#A78BFA',
            }} />
          ))}
        </Box>
      </ReviewSection>

      <ReviewSection title={`Career (${form.career_history.filter(r => r.company).length} roles)`}>
        {form.career_history.filter(r => r.company).map((r, i) => (
          <KV key={i} label={r.title || '—'} value={`${r.company} · ${r.duration_months}mo`} />
        ))}
      </ReviewSection>

      <ReviewSection title="Preferences">
        <KV label="Notice"    value={`${rs.notice_period_days} days`} />
        <KV label="Work Mode" value={rs.preferred_work_mode} />
        <KV label="Open to Work" value={rs.open_to_work_flag ? 'Yes' : 'No'} />
        <KV label="Relocate"  value={rs.willing_to_relocate ? 'Yes' : 'No'} />
        <KV label="Salary"    value={rs.expected_salary_range_inr_lpa.min || rs.expected_salary_range_inr_lpa.max
          ? `₹${rs.expected_salary_range_inr_lpa.min || 0}–${rs.expected_salary_range_inr_lpa.max || 0} LPA`
          : '—'} />
      </ReviewSection>

      <Alert severity="success" sx={{ fontSize: 12 }}>
        Your profile will be stored in the database and included in future ranking runs.
      </Alert>
    </Box>
  )
}

// ── Success ────────────────────────────────────────────────────
const SECTION_LABELS = {
  profile_basics: 'Profile Basics',
  skills:         'Skills',
  career_history: 'Career History',
  education:      'Education',
  extra:          'Extra',
  preferences:    'Preferences',
}

function SuccessScreen({ result, onReset }) {
  const bd    = result.completeness_breakdown || {}
  const score = result.completeness_score ?? 0
  const scoreColor = score >= 75 ? '#10B981' : score >= 50 ? '#F59E0B' : '#F87171'

  return (
    <Box sx={{ flex: 1, display: 'flex', justifyContent: 'center', alignItems: 'center', p: 4, bgcolor: 'background.default' }}>
      <Paper variant="outlined" sx={{ maxWidth: 480, width: '100%', p: 4, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 3, textAlign: 'center' }}>
        <Box sx={{ width: 56, height: 56, borderRadius: '50%', bgcolor: 'rgba(16,185,129,0.12)', border: '1px solid rgba(16,185,129,0.4)', display: 'grid', placeItems: 'center', fontSize: 24, color: '#10B981' }}>
          ✓
        </Box>
        <Box>
          <Typography variant="h6" sx={{ fontWeight: 700, mb: 0.5 }}>Application Submitted</Typography>
          <Typography sx={{ fontFamily: 'monospace', fontSize: 12, color: 'text.secondary' }}>
            ID: <Box component="span" sx={{ color: 'primary.main' }}>{result.candidate_id}</Box>
          </Typography>
        </Box>

        <Paper variant="outlined" sx={{ width: '100%', p: 2.5, bgcolor: '#1C2129', textAlign: 'left' }}>
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 1.5 }}>
            <Typography sx={{ fontSize: 12, fontWeight: 600 }}>Profile Completeness</Typography>
            <Typography sx={{ fontFamily: 'monospace', fontSize: 18, fontWeight: 800, color: scoreColor }}>{score}%</Typography>
          </Box>
          <LinearProgress variant="determinate" value={score} sx={{ mb: 2, height: 5, '& .MuiLinearProgress-bar': { bgcolor: scoreColor } }} />
          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
            {Object.entries(SECTION_LABELS).map(([key, label]) => {
              const sec = bd[key]
              if (!sec) return null
              const pct = Math.round((sec.earned / sec.max) * 100)
              const c = pct >= 75 ? '#10B981' : pct >= 40 ? '#F59E0B' : '#F87171'
              return (
                <Box key={key} sx={{ display: 'grid', gridTemplateColumns: '1fr auto auto', alignItems: 'center', gap: 1.5 }}>
                  <Typography sx={{ fontSize: 11, color: 'text.disabled' }}>{label}</Typography>
                  <LinearProgress variant="determinate" value={pct} sx={{ width: 100, '& .MuiLinearProgress-bar': { bgcolor: c } }} />
                  <Typography sx={{ fontFamily: 'monospace', fontSize: 11, fontWeight: 700, color: c, minWidth: 36, textAlign: 'right' }}>
                    {sec.earned}/{sec.max}
                  </Typography>
                </Box>
              )
            })}
          </Box>
        </Paper>

        <Typography sx={{ fontSize: 12, color: 'text.disabled', lineHeight: 1.7 }}>
          Your profile is now in the database and will appear in future ranking runs.
        </Typography>
        <Button variant="contained" onClick={onReset}>Submit Another Application</Button>
      </Paper>
    </Box>
  )
}

// ── Shared primitives ──────────────────────────────────────────
function SectionHead({ title, sub }) {
  return (
    <Box sx={{ mb: 0.5 }}>
      <Typography sx={{ fontSize: 15, fontWeight: 700, letterSpacing: '-0.01em' }}>{title}</Typography>
      {sub && <Typography sx={{ fontSize: 12, color: 'text.disabled', mt: 0.25 }}>{sub}</Typography>}
    </Box>
  )
}

function FieldGroup({ label, children }) {
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1.5 }}>
      <Typography sx={{ fontFamily: 'monospace', fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.08em', color: 'text.disabled', pb: 0.75, borderBottom: '1px solid', borderColor: 'divider' }}>
        {label}
      </Typography>
      {children}
    </Box>
  )
}

function Row2({ children }) {
  return (
    <Box sx={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 1.5 }}>
      {children}
    </Box>
  )
}

function SF({ label, value, onChange, children }) {
  return (
    <FormControl size="small" fullWidth>
      <InputLabel sx={{ fontSize: 12 }}>{label}</InputLabel>
      <Select value={value} label={label} onChange={e => onChange(e.target.value)} sx={{ fontSize: 12 }}>
        <MenuItem value=""><em>Select…</em></MenuItem>
        {children}
      </Select>
    </FormControl>
  )
}

function ArrayCard({ label, onRemove, children }) {
  return (
    <Paper variant="outlined" sx={{ bgcolor: '#1C2129', overflow: 'hidden' }}>
      <Box sx={{ px: 2, py: 1, borderBottom: '1px solid', borderColor: 'divider', display: 'flex', justifyContent: 'space-between', alignItems: 'center', bgcolor: '#161B22' }}>
        <Typography sx={{ fontFamily: 'monospace', fontSize: 10, color: 'text.disabled', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
          {label}
        </Typography>
        {onRemove && (
          <IconButton size="small" onClick={onRemove} sx={{ color: 'error.main', opacity: 0.7, '&:hover': { opacity: 1 } }}>
            <DeleteIcon fontSize="small" />
          </IconButton>
        )}
      </Box>
      <Box sx={{ p: 2, display: 'flex', flexDirection: 'column', gap: 1.5 }}>
        {children}
      </Box>
    </Paper>
  )
}

function AddBtn({ onClick, children }) {
  return (
    <Button
      variant="outlined"
      startIcon={<AddIcon />}
      onClick={onClick}
      sx={{
        alignSelf: 'flex-start', fontSize: 12,
        color: 'primary.main',
        borderColor: 'rgba(245,158,11,0.35)',
        borderStyle: 'dashed',
        '&:hover': { borderColor: 'primary.main', bgcolor: 'rgba(245,158,11,0.05)' },
      }}
    >
      {children}
    </Button>
  )
}

function ReviewSection({ title, children }) {
  return (
    <Paper variant="outlined" sx={{ overflow: 'hidden' }}>
      <Box sx={{ px: 2, py: 1, bgcolor: '#1C2129', borderBottom: '1px solid', borderColor: 'divider' }}>
        <Typography sx={{ fontFamily: 'monospace', fontSize: 11, fontWeight: 700, color: 'primary.main', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
          {title}
        </Typography>
      </Box>
      <Box sx={{ px: 2, py: 1.5, display: 'flex', flexDirection: 'column', gap: 0.75 }}>
        {children}
      </Box>
    </Paper>
  )
}

function KV({ label, value }) {
  return (
    <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 2 }}>
      <Typography sx={{ fontSize: 12, color: 'text.disabled', flexShrink: 0 }}>{label}</Typography>
      <Typography sx={{ fontSize: 12, textAlign: 'right' }}>{value || '—'}</Typography>
    </Box>
  )
}
