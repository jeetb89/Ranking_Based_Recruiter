import { useState, useRef } from 'react'
import Box from '@mui/material/Box'
import Tabs from '@mui/material/Tabs'
import Tab from '@mui/material/Tab'
import Typography from '@mui/material/Typography'
import TextField from '@mui/material/TextField'
import Slider from '@mui/material/Slider'
import FormControlLabel from '@mui/material/FormControlLabel'
import Checkbox from '@mui/material/Checkbox'
import Button from '@mui/material/Button'
import Chip from '@mui/material/Chip'
import Alert from '@mui/material/Alert'
import Divider from '@mui/material/Divider'
import TagInput from './TagInput'

// ── JD presets ────────────────────────────────────────────────────────────────
// Clicking a preset fills the entire form; user then tweaks before ranking.
const JD_PRESETS = [
  {
    id: 'retrieval',
    label: 'Search / Retrieval',
    title: 'Senior Search Engineer',
    must_have_skills: ['embeddings', 'elasticsearch', 'vector database', 'semantic search', 'python', 'retrieval'],
    nice_to_have_skills: ['langchain', 'qdrant', 'faiss', 'huggingface', 'bm25'],
    core_domains: ['retrieval'],
    min_years: 5, max_years: 9, max_notice_days: 90,
  },
  {
    id: 'nlp',
    label: 'NLP / LLM',
    title: 'Senior NLP Engineer',
    must_have_skills: ['python', 'transformers', 'huggingface', 'bert', 'llm'],
    nice_to_have_skills: ['langchain', 'rag', 'openai', 'fine-tuning', 'pytorch'],
    core_domains: ['nlp'],
    min_years: 4, max_years: 8, max_notice_days: 90,
  },
  {
    id: 'cv',
    label: 'Computer Vision',
    title: 'Computer Vision Engineer',
    must_have_skills: ['pytorch', 'opencv', 'object detection', 'computer vision', 'python'],
    nice_to_have_skills: ['yolo', 'tensorflow', 'image classification', 'torchvision'],
    core_domains: ['cv'],
    min_years: 3, max_years: 7, max_notice_days: 60,
  },
  {
    id: 'data_eng',
    label: 'Data Engineering',
    title: 'Senior Data Engineer',
    must_have_skills: ['spark', 'kafka', 'airflow', 'python', 'sql'],
    nice_to_have_skills: ['dbt', 'databricks', 'snowflake', 'kubernetes'],
    core_domains: ['data_eng'],
    min_years: 4, max_years: 8, max_notice_days: 60,
  },
  {
    id: 'mlops',
    label: 'MLOps / Platform',
    title: 'MLOps Engineer',
    must_have_skills: ['kubernetes', 'docker', 'mlflow', 'python', 'ci/cd'],
    nice_to_have_skills: ['kubeflow', 'airflow', 'terraform', 'prometheus'],
    core_domains: ['data_eng', 'nlp'],
    min_years: 4, max_years: 8, max_notice_days: 60,
  },
  {
    id: 'speech',
    label: 'Speech / Audio',
    title: 'Speech Engineer',
    must_have_skills: ['python', 'wav2vec', 'asr', 'speech recognition', 'librosa'],
    nice_to_have_skills: ['whisper', 'kaldi', 'tts', 'pytorch'],
    core_domains: ['speech'],
    min_years: 3, max_years: 7, max_notice_days: 90,
  },
]

const DOMAINS = [
  { value: 'retrieval', label: 'Retrieval / Search' },
  { value: 'nlp',       label: 'NLP / LLM' },
  { value: 'data_eng',  label: 'Data Engineering' },
  { value: 'cv',        label: 'Computer Vision' },
  { value: 'speech',    label: 'Speech / Audio' },
]

const EMPTY_STATE = {
  title: '',
  minYears: 3,
  maxYears: 8,
  notice: 90,
  topN: 100,
  mustSkills: [],
  niceSkills: [],
  domains: [],
  locations: [],
  disqServices: false,
  disqMgmt: false,
  activePreset: null,
}

export default function Sidebar({ onRank, onParseJD, loading }) {
  const [tab, setTab] = useState(0)

  const [title,        setTitle]        = useState(EMPTY_STATE.title)
  const [minYears,     setMinYears]     = useState(EMPTY_STATE.minYears)
  const [maxYears,     setMaxYears]     = useState(EMPTY_STATE.maxYears)
  const [notice,       setNotice]       = useState(EMPTY_STATE.notice)
  const [topN,         setTopN]         = useState(EMPTY_STATE.topN)
  const [mustSkills,   setMustSkills]   = useState(EMPTY_STATE.mustSkills)
  const [niceSkills,   setNiceSkills]   = useState(EMPTY_STATE.niceSkills)
  const [domains,      setDomains]      = useState(EMPTY_STATE.domains)
  const [locations,    setLocations]    = useState(EMPTY_STATE.locations)
  const [disqServices, setDisqServices] = useState(EMPTY_STATE.disqServices)
  const [disqMgmt,     setDisqMgmt]     = useState(EMPTY_STATE.disqMgmt)
  const [activePreset, setActivePreset] = useState(EMPTY_STATE.activePreset)

  const [file,       setFile]       = useState(null)
  const [dragging,   setDragging]   = useState(false)
  const fileRef = useRef()

  const [pasteText,  setPasteText]  = useState('')
  const [parsing,    setParsing]    = useState(false)
  const [parseError, setParseError] = useState(null)
  const [parsedInfo, setParsedInfo] = useState(null)

  function applyPreset(preset) {
    setTitle(preset.title)
    setMustSkills(preset.must_have_skills)
    setNiceSkills(preset.nice_to_have_skills)
    setDomains(preset.core_domains)
    setMinYears(preset.min_years)
    setMaxYears(preset.max_years)
    setNotice(preset.max_notice_days)
    setActivePreset(preset.id)
    setLocations([])
    setDisqServices(false)
    setDisqMgmt(false)
    setTab(0)
  }

  function handleReset() {
    setTitle(EMPTY_STATE.title)
    setMinYears(EMPTY_STATE.minYears)
    setMaxYears(EMPTY_STATE.maxYears)
    setNotice(EMPTY_STATE.notice)
    setTopN(EMPTY_STATE.topN)
    setMustSkills(EMPTY_STATE.mustSkills)
    setNiceSkills(EMPTY_STATE.niceSkills)
    setDomains(EMPTY_STATE.domains)
    setLocations(EMPTY_STATE.locations)
    setDisqServices(EMPTY_STATE.disqServices)
    setDisqMgmt(EMPTY_STATE.disqMgmt)
    setActivePreset(null)
    setParsedInfo(null)
  }

  function toggleDomain(val) {
    setDomains(d => d.includes(val) ? d.filter(x => x !== val) : [...d, val])
    setActivePreset(null)
  }

  function buildPayload() {
    const disq = []
    if (disqServices) disq.push('services')
    if (disqMgmt)     disq.push('management')
    return {
      title:                      title || 'AI Engineer',
      must_have_skills:           mustSkills,
      nice_to_have_skills:        niceSkills,
      core_domains:               domains,
      min_years:                  Number(minYears),
      max_years:                  Number(maxYears),
      max_notice_days:            Number(notice),
      preferred_locations:        locations,
      dealbreaker_company_types:  disq,
      top_n:                      Number(topN),
    }
  }

  function applyParsed(parsed) {
    if (parsed.title?.trim())               setTitle(parsed.title.trim())
    if (parsed.must_have_skills?.length)    setMustSkills(parsed.must_have_skills)
    if (parsed.nice_to_have_skills?.length) setNiceSkills(parsed.nice_to_have_skills)
    if (parsed.min_years)                   setMinYears(parsed.min_years)
    if (parsed.max_years)                   setMaxYears(parsed.max_years)
    if (parsed.max_notice_days)             setNotice(parsed.max_notice_days)
    if (parsed.core_domains?.length)        setDomains(parsed.core_domains)
    if (parsed.preferred_locations?.length) setLocations(parsed.preferred_locations)
    setActivePreset(null)
  }

  async function handleFormSubmit(e) {
    e.preventDefault()
    if (!mustSkills.length) return
    onRank(buildPayload())
  }

  async function runParse(fd) {
    setParseError(null)
    setParsedInfo(null)
    setParsing(true)
    try {
      const parsed = await onParseJD(fd)
      applyParsed(parsed)
      setParsedInfo({
        title:   parsed.title?.trim() || null,
        skills:  parsed.must_have_skills?.length ?? 0,
        nice:    parsed.nice_to_have_skills?.length ?? 0,
        years:   parsed.min_years && parsed.max_years ? `${parsed.min_years}–${parsed.max_years}` : null,
        domains: parsed.core_domains?.length ?? 0,
      })
      setTab(0)
    } catch (e) {
      setParseError(e.message || 'Parse failed — check the file or text and try again')
    } finally {
      setParsing(false)
    }
  }

  async function handleUploadParse() {
    if (!file || parsing) return
    const fd = new FormData()
    fd.append('file', file)
    await runParse(fd)
  }

  async function handlePasteParse() {
    if (!pasteText.trim() || parsing) return
    const fd = new FormData()
    fd.append('text', pasteText)
    await runParse(fd)
  }

  const isFormDirty = mustSkills.length > 0 || title.length > 0 || domains.length > 0

  return (
    <Box sx={{
      width: 360, flexShrink: 0,
      bgcolor: 'background.paper',
      borderRight: '1px solid', borderColor: 'divider',
      display: 'flex', flexDirection: 'column',
      overflow: 'hidden',
    }}>
      {/* Header */}
      <Box sx={{ px: 2.5, pt: 2, pb: 1.5, borderBottom: '1px solid', borderColor: 'divider', flexShrink: 0 }}>
        <Box sx={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between' }}>
          <Typography sx={{ fontSize: 13, fontWeight: 700, letterSpacing: '-0.01em' }}>
            Job Description
          </Typography>
          {isFormDirty && (
            <Button
              size="small"
              onClick={handleReset}
              sx={{ fontSize: 10, color: 'text.disabled', minWidth: 0, px: 0.5, py: 0 }}
            >
              Clear
            </Button>
          )}
        </Box>
        <Typography sx={{ fontSize: 11, color: 'text.disabled', mt: 0.25, mb: 1.5 }}>
          Pick a preset or fill the form, then rank
        </Typography>

        {/* Quick-fill presets */}
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
          {JD_PRESETS.map(p => (
            <Chip
              key={p.id}
              label={p.label}
              size="small"
              variant={activePreset === p.id ? 'filled' : 'outlined'}
              onClick={() => applyPreset(p)}
              sx={{
                fontSize: 10,
                height: 22,
                fontFamily: 'monospace',
                cursor: 'pointer',
                borderColor: activePreset === p.id ? 'primary.main' : 'divider',
                bgcolor: activePreset === p.id ? 'primary.main' : 'transparent',
                color: activePreset === p.id ? '#fff' : 'text.secondary',
                '&:hover': {
                  borderColor: 'primary.main',
                  bgcolor: activePreset === p.id ? 'primary.main' : 'rgba(245,158,11,0.08)',
                },
                transition: 'all .15s',
              }}
            />
          ))}
        </Box>
      </Box>

      {/* Tabs */}
      <Tabs
        value={tab}
        onChange={(_, v) => setTab(v)}
        sx={{ borderBottom: '1px solid', borderColor: 'divider', flexShrink: 0, minHeight: 38 }}
      >
        <Tab label="Build Form"  sx={{ flex: 1, fontSize: 11, minHeight: 38 }} />
        <Tab label="Upload File" sx={{ flex: 1, fontSize: 11, minHeight: 38 }} />
        <Tab label="Paste Text"  sx={{ flex: 1, fontSize: 11, minHeight: 38 }} />
      </Tabs>

      {/* ── Form tab ── */}
      {tab === 0 && (
        <Box
          component="form"
          onSubmit={handleFormSubmit}
          sx={{ flex: 1, overflowY: 'auto', p: 2.5, display: 'flex', flexDirection: 'column', gap: 2.5 }}
        >
          {parsedInfo && (
            <Alert
              severity="success"
              onClose={() => setParsedInfo(null)}
              sx={{ fontSize: 11, py: 0.5 }}
            >
              {parsedInfo.title && <><strong>{parsedInfo.title}</strong> — </>}
              <strong>{parsedInfo.skills} must-have</strong>
              {parsedInfo.nice > 0 && <>, <strong>{parsedInfo.nice} nice-to-have</strong></>}
              {parsedInfo.years && <> skills, <strong>{parsedInfo.years}y</strong> exp</>}
              {parsedInfo.domains > 0 && <>, <strong>{parsedInfo.domains} domains</strong></>}
              {' '}— form filled
            </Alert>
          )}

          <Section label="Role">
            <TextField
              label="Job Title"
              value={title}
              onChange={e => { setTitle(e.target.value); setActivePreset(null) }}
              placeholder="e.g. Senior ML Engineer"
              fullWidth
            />
            <Box sx={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 1 }}>
              <TextField
                label="Min Exp (yrs)"
                type="number"
                value={minYears}
                inputProps={{ min: 0, max: 30 }}
                onChange={e => setMinYears(e.target.value)}
              />
              <TextField
                label="Max Exp (yrs)"
                type="number"
                value={maxYears}
                inputProps={{ min: 0, max: 30 }}
                onChange={e => setMaxYears(e.target.value)}
              />
            </Box>
            <Box>
              <Typography sx={{ fontSize: 11, color: 'text.secondary', mb: 1 }}>
                Max Notice Period: <strong>{notice} days</strong>
              </Typography>
              <Slider value={notice} min={0} max={180} step={15}
                onChange={(_, v) => setNotice(v)} />
            </Box>
          </Section>

          <Section label="Must-Have Skills">
            <TagInput
              tags={mustSkills}
              onChange={v => { setMustSkills(v); setActivePreset(null) }}
              variant="must"
              placeholder="type skill + Enter…"
            />
            <Typography sx={{ fontSize: 10, color: 'text.disabled' }}>
              Candidates missing all must-haves are filtered out. 33% of score.
            </Typography>
          </Section>

          <Section label="Nice-to-Have Skills">
            <TagInput
              tags={niceSkills}
              onChange={v => { setNiceSkills(v); setActivePreset(null) }}
              variant="nice"
              placeholder="type skill + Enter…"
            />
          </Section>

          <Section label="Domain Focus *">
            <Box sx={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 0.25 }}>
              {DOMAINS.map(d => (
                <FormControlLabel
                  key={d.value}
                  control={
                    <Checkbox
                      size="small"
                      checked={domains.includes(d.value)}
                      onChange={() => toggleDomain(d.value)}
                    />
                  }
                  label={d.label}
                  sx={{ mx: 0, '& .MuiFormControlLabel-label': { fontSize: 11 } }}
                />
              ))}
            </Box>
            {domains.length === 0 && (
              <Typography sx={{ fontSize: 10, color: 'error.main' }}>
                Select at least one domain — required for domain alignment scoring.
              </Typography>
            )}
          </Section>

          <Section label="Preferred Locations">
            <TagInput
              tags={locations}
              onChange={setLocations}
              variant="location"
              placeholder="India, Bangalore, Remote…"
            />
            <Typography sx={{ fontSize: 10, color: 'text.disabled' }}>
              Candidates in these locations get a small availability bonus. Leave empty to ignore location.
            </Typography>
          </Section>

          <Section label="Disqualifiers">
            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.25 }}>
              <FormControlLabel
                control={
                  <Checkbox
                    size="small"
                    checked={disqServices}
                    onChange={e => setDisqServices(e.target.checked)}
                  />
                }
                label="Exclude services-only (TCS, Infosys…)"
                sx={{ mx: 0, '& .MuiFormControlLabel-label': { fontSize: 11 } }}
              />
              <FormControlLabel
                control={
                  <Checkbox
                    size="small"
                    checked={disqMgmt}
                    onChange={e => setDisqMgmt(e.target.checked)}
                  />
                }
                label="Exclude management-track only"
                sx={{ mx: 0, '& .MuiFormControlLabel-label': { fontSize: 11 } }}
              />
            </Box>
          </Section>

          <Section label="Result Size">
            <Typography sx={{ fontSize: 11, color: 'text.secondary', mb: 1 }}>
              Return top <strong>{topN}</strong> candidates
            </Typography>
            <Slider value={topN} min={10} max={100} step={10}
              onChange={(_, v) => setTopN(v)} />
          </Section>

          <Box sx={{ mt: 'auto', display: 'flex', flexDirection: 'column', gap: 1 }}>
            {mustSkills.length === 0 && (
              <Typography sx={{ fontSize: 10, color: 'error.main', textAlign: 'center' }}>
                Must-have skills are required
              </Typography>
            )}
            {mustSkills.length > 0 && domains.length === 0 && (
              <Typography sx={{ fontSize: 10, color: 'error.main', textAlign: 'center' }}>
                Select at least one domain
              </Typography>
            )}
            <Button
              type="submit"
              variant="contained"
              disabled={loading || mustSkills.length === 0 || domains.length === 0}
              fullWidth
              sx={{ py: 1.25, fontSize: 12, fontWeight: 700 }}
            >
              {loading ? 'Ranking…' : '▶  Rank Candidates'}
            </Button>
          </Box>
        </Box>
      )}

      {/* ── Upload tab ── */}
      {tab === 1 && (
        <Box sx={{ flex: 1, overflowY: 'auto', p: 2.5, display: 'flex', flexDirection: 'column', gap: 2.5 }}>
          <Section label="Upload JD File">
            <Box
              onClick={() => fileRef.current?.click()}
              onDragOver={e => { e.preventDefault(); setDragging(true) }}
              onDragLeave={() => setDragging(false)}
              onDrop={e => {
                e.preventDefault(); setDragging(false)
                const f = e.dataTransfer.files[0]; if (f) setFile(f)
              }}
              sx={{
                border: '1px dashed',
                borderColor: dragging ? 'primary.main' : '#30363D',
                p: 3.5, textAlign: 'center', cursor: 'pointer',
                bgcolor: dragging ? 'rgba(245,158,11,0.04)' : 'transparent',
                transition: 'all .15s',
                '&:hover': { borderColor: 'primary.main', bgcolor: 'rgba(245,158,11,0.04)' },
              }}
            >
              <input ref={fileRef} type="file" accept=".md,.txt,.docx" style={{ display: 'none' }}
                onChange={e => setFile(e.target.files[0])} />
              <Typography sx={{ fontSize: 22, opacity: 0.5, mb: 1 }}>📄</Typography>
              <Typography sx={{ fontSize: 12, color: 'text.secondary', fontFamily: 'monospace' }}>
                {file ? file.name : 'Drop file here or click to browse'}
              </Typography>
              <Typography sx={{ fontSize: 10, color: 'text.disabled', mt: 0.5 }}>
                .md · .txt · .docx accepted
              </Typography>
            </Box>
            <Typography sx={{ fontSize: 10, color: 'text.disabled' }}>
              Extracts skills, experience range, and domains — auto-fills Build Form tab.
            </Typography>
          </Section>
          {parseError && (
            <Alert severity="error" onClose={() => setParseError(null)} sx={{ fontSize: 11, py: 0.5 }}>
              {parseError}
            </Alert>
          )}
          <Button
            variant="contained"
            disabled={!file || parsing}
            onClick={handleUploadParse}
            fullWidth
            sx={{ mt: 'auto', py: 1.25, fontSize: 12, fontWeight: 700 }}
          >
            {parsing ? 'Parsing…' : '▶  Parse & Fill Form'}
          </Button>
        </Box>
      )}

      {/* ── Paste tab ── */}
      {tab === 2 && (
        <Box sx={{ flex: 1, overflowY: 'auto', p: 2.5, display: 'flex', flexDirection: 'column', gap: 2.5 }}>
          <Section label="Paste JD Text">
            <TextField
              multiline
              rows={14}
              fullWidth
              value={pasteText}
              onChange={e => setPasteText(e.target.value)}
              placeholder={'Paste your full job description here…\n\nThe parser will extract:\n• Skills (must-have + nice-to-have)\n• Experience range\n• Domain signals\n• Notice period'}
              sx={{ '& textarea': { fontFamily: 'monospace', fontSize: 11 } }}
            />
            <Typography sx={{ fontSize: 10, color: 'text.disabled' }}>
              Fields are extracted and auto-filled in Build Form tab. You can then adjust before ranking.
            </Typography>
          </Section>
          {parseError && (
            <Alert severity="error" onClose={() => setParseError(null)} sx={{ fontSize: 11, py: 0.5 }}>
              {parseError}
            </Alert>
          )}
          <Button
            variant="contained"
            disabled={!pasteText.trim() || parsing}
            onClick={handlePasteParse}
            fullWidth
            sx={{ mt: 'auto', py: 1.25, fontSize: 12, fontWeight: 700 }}
          >
            {parsing ? 'Parsing…' : '▶  Parse & Fill Form'}
          </Button>
        </Box>
      )}
    </Box>
  )
}

function Section({ label, children }) {
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1.25 }}>
      <Typography sx={{
        fontFamily: 'monospace',
        fontSize: 9,
        textTransform: 'uppercase',
        letterSpacing: '0.09em',
        color: 'text.disabled',
        pb: 0.75,
        borderBottom: '1px solid',
        borderColor: 'divider',
      }}>
        {label}
      </Typography>
      {children}
    </Box>
  )
}
