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
import Alert from '@mui/material/Alert'
import TagInput from './TagInput'

const DEFAULT_MUST = [
  'embeddings', 'retrieval', 'vector database', 'elasticsearch',
  'semantic search', 'sentence transformers', 'python', 'bm25',
]
const DEFAULT_NICE = ['langchain', 'qdrant', 'faiss', 'huggingface']

const DOMAINS = [
  { value: 'retrieval', label: 'Retrieval / Search' },
  { value: 'nlp',       label: 'NLP / LLM' },
  { value: 'data_eng',  label: 'Data Engineering' },
  { value: 'cv',        label: 'Computer Vision' },
  { value: 'speech',    label: 'Speech / Audio' },
]

export default function Sidebar({ onRank, onParseJD, loading }) {
  const [tab, setTab] = useState(0)

  const [title,      setTitle]      = useState('Senior AI Engineer')
  const [minYears,   setMinYears]   = useState(5)
  const [maxYears,   setMaxYears]   = useState(9)
  const [notice,     setNotice]     = useState(90)
  const [topN,       setTopN]       = useState(100)
  const [mustSkills, setMustSkills] = useState(DEFAULT_MUST)
  const [niceSkills, setNiceSkills] = useState(DEFAULT_NICE)
  const [domains,    setDomains]    = useState(['retrieval', 'nlp'])
  const [disqServices, setDisqServices] = useState(true)
  const [disqMgmt,     setDisqMgmt]     = useState(false)

  const [file,       setFile]       = useState(null)
  const [dragging,   setDragging]   = useState(false)
  const fileRef = useRef()

  const [pasteText,  setPasteText]  = useState('')
  const [parsing,    setParsing]    = useState(false)
  const [parseError, setParseError] = useState(null)
  const [parsedInfo, setParsedInfo] = useState(null)

  function toggleDomain(val) {
    setDomains(d => d.includes(val) ? d.filter(x => x !== val) : [...d, val])
  }

  function buildPayload() {
    const disq = []
    if (disqServices) disq.push('services')
    if (disqMgmt)     disq.push('management')
    return {
      title,
      must_have_skills:           mustSkills,
      nice_to_have_skills:        niceSkills,
      core_domains:               domains,
      min_years:                  Number(minYears),
      max_years:                  Number(maxYears),
      max_notice_days:            Number(notice),
      dealbreaker_company_types:  disq,
      top_n:                      Number(topN),
    }
  }

  function applyParsed(parsed) {
    if (parsed.must_have_skills?.length)  setMustSkills(parsed.must_have_skills)
    if (parsed.nice_to_have_skills?.length) setNiceSkills(parsed.nice_to_have_skills)
    if (parsed.min_years)       setMinYears(parsed.min_years)
    if (parsed.max_years)       setMaxYears(parsed.max_years)
    if (parsed.max_notice_days) setNotice(parsed.max_notice_days)
    if (parsed.core_domains?.length) setDomains(parsed.core_domains)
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
        skills: parsed.must_have_skills?.length ?? 0,
        years:  parsed.min_years && parsed.max_years ? `${parsed.min_years}–${parsed.max_years}` : null,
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

  return (
    <Box sx={{
      width: 360, flexShrink: 0,
      bgcolor: 'background.paper',
      borderRight: '1px solid', borderColor: 'divider',
      display: 'flex', flexDirection: 'column',
      overflow: 'hidden',
    }}>
      {/* Header */}
      <Box sx={{ px: 2.5, py: 2, borderBottom: '1px solid', borderColor: 'divider', flexShrink: 0 }}>
        <Typography sx={{ fontSize: 13, fontWeight: 700, letterSpacing: '-0.01em' }}>
          Job Description
        </Typography>
        <Typography sx={{ fontSize: 11, color: 'text.disabled', mt: 0.25 }}>
          Configure the role to rank candidates against
        </Typography>
      </Box>

      {/* Tabs */}
      <Tabs
        value={tab}
        onChange={(_, v) => setTab(v)}
        sx={{ borderBottom: '1px solid', borderColor: 'divider', flexShrink: 0, minHeight: 38 }}
      >
        <Tab label="Build Form"   sx={{ flex: 1 }} />
        <Tab label="Upload File"  sx={{ flex: 1 }} />
        <Tab label="Paste Text"   sx={{ flex: 1 }} />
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
              Parsed: <strong>{parsedInfo.skills} skills</strong>
              {parsedInfo.years  && <>, <strong>{parsedInfo.years}y</strong> exp range</>}
              {parsedInfo.domains > 0 && <>, <strong>{parsedInfo.domains} domains</strong></>}
              {' '}— form updated
            </Alert>
          )}
          <Section label="Role Basics">
            <TextField
              label="Job Title"
              value={title}
              onChange={e => setTitle(e.target.value)}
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
                Max Notice: {notice} days
              </Typography>
              <Slider
                value={notice}
                min={0} max={180}
                onChange={(_, v) => setNotice(v)}
              />
            </Box>
          </Section>

          <Section label="Must-Have Skills">
            <TagInput tags={mustSkills} onChange={setMustSkills} variant="must" />
            <Typography sx={{ fontSize: 10, color: 'text.disabled' }}>
              Core skill-match score (30% weight)
            </Typography>
          </Section>

          <Section label="Nice-to-Have Skills">
            <TagInput tags={niceSkills} onChange={setNiceSkills} variant="nice" />
          </Section>

          <Section label="Core Domains">
            <Box sx={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 0.5 }}>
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
          </Section>

          <Section label="Disqualifiers">
            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.5 }}>
              <FormControlLabel
                control={
                  <Checkbox
                    size="small"
                    checked={disqServices}
                    onChange={e => setDisqServices(e.target.checked)}
                  />
                }
                label="Services-only (TCS/Infosys…)"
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
                label="Management track only"
                sx={{ mx: 0, '& .MuiFormControlLabel-label': { fontSize: 11 } }}
              />
            </Box>
          </Section>

          <Section label="Results">
            <Typography sx={{ fontSize: 11, color: 'text.secondary', mb: 1 }}>
              Return top {topN} candidates
            </Typography>
            <Slider
              value={topN}
              min={10} max={100} step={10}
              onChange={(_, v) => setTopN(v)}
            />
          </Section>

          <Button
            type="submit"
            variant="contained"
            disabled={loading || !mustSkills.length}
            fullWidth
            sx={{ mt: 'auto', py: 1.25, fontSize: 12, fontWeight: 700 }}
          >
            {loading ? 'Ranking…' : '▶ Rank Candidates'}
          </Button>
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
                p: 3.5,
                textAlign: 'center',
                cursor: 'pointer',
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
              The file will be parsed to extract skills, experience range, and domains. Fields will auto-fill in Build Form.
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
            {parsing ? 'Parsing…' : '▶ Parse & Fill Form'}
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
              placeholder={'Paste your full job description here…\n\nThe parser extracts:\n• Experience range (e.g. "5-9 years")\n• Skill keywords\n• Domain signals'}
              sx={{ '& textarea': { fontFamily: 'monospace', fontSize: 11 } }}
            />
            <Typography sx={{ fontSize: 10, color: 'text.disabled' }}>
              Fields will be extracted and auto-filled in Build Form.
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
            {parsing ? 'Parsing…' : '▶ Parse & Fill Form'}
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
