import Autocomplete from '@mui/material/Autocomplete'
import TextField from '@mui/material/TextField'
import Chip from '@mui/material/Chip'

const CHIP_COLORS = {
  must: { bg: 'rgba(167,139,250,0.12)', border: 'rgba(167,139,250,0.3)', color: '#A78BFA' },
  nice: { bg: 'rgba(96,165,250,0.10)',  border: 'rgba(96,165,250,0.25)',  color: '#60A5FA' },
}

export default function TagInput({ tags, onChange, variant = 'must', placeholder = 'type + Enter…' }) {
  const colors = CHIP_COLORS[variant] || CHIP_COLORS.must

  return (
    <Autocomplete
      multiple
      freeSolo
      options={[]}
      value={tags}
      onChange={(_, newValue) => onChange(newValue)}
      renderTags={(value, getTagProps) =>
        value.map((option, index) => {
          const { key, ...tagProps } = getTagProps({ index })
          return (
            <Chip
              key={key}
              label={option}
              size="small"
              {...tagProps}
              sx={{
                bgcolor: colors.bg,
                border: `1px solid ${colors.border}`,
                color: colors.color,
                fontFamily: 'monospace',
                fontSize: 10,
                height: 22,
                '& .MuiChip-deleteIcon': { color: colors.color, opacity: 0.6, fontSize: 14 },
              }}
            />
          )
        })
      }
      renderInput={(params) => (
        <TextField
          {...params}
          placeholder={tags.length ? '' : placeholder}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && e.target.value.trim()) {
              e.preventDefault()
              const val = e.target.value.replace(/,/g, '').trim()
              if (val && !tags.includes(val)) onChange([...tags, val])
              // clear input via params ref
              if (params.inputProps.onChange) {
                params.inputProps.onChange({ target: { value: '' } })
              }
            }
          }}
          sx={{
            '& .MuiInputBase-root': { flexWrap: 'wrap', gap: 0.5, padding: '6px 8px' },
            '& .MuiInputBase-input': { minWidth: 80, flexGrow: 1 },
          }}
        />
      )}
    />
  )
}
