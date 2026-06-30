import { createTheme } from '@mui/material/styles'

export const theme = createTheme({
  palette: {
    mode: 'dark',
    primary:    { main: '#F59E0B', contrastText: '#000' },
    secondary:  { main: '#A78BFA' },
    success:    { main: '#10B981' },
    error:      { main: '#F87171' },
    info:       { main: '#60A5FA' },
    warning:    { main: '#F59E0B' },
    background: { default: '#0D1117', paper: '#161B22' },
    divider:    '#21262D',
    text: {
      primary:   '#E6EDF3',
      secondary: '#8B949E',
      disabled:  '#484F58',
    },
  },
  shape: { borderRadius: 2 },
  typography: {
    fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
    fontSize: 12,
  },
  components: {
    MuiCssBaseline: {
      styleOverrides: {
        '*, *::before, *::after': { boxSizing: 'border-box' },
        'html, body, #root': { height: '100%' },
        'input, textarea, select': { font: 'inherit' },
        '::-webkit-scrollbar': { width: 4, height: 4 },
        '::-webkit-scrollbar-thumb': { background: '#30363D', borderRadius: 2 },
        button: { cursor: 'pointer' },
      },
    },
    MuiAppBar: {
      defaultProps: { elevation: 0 },
      styleOverrides: {
        root: { background: '#161B22', borderBottom: '1px solid #21262D' },
      },
    },
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: {
        root: { textTransform: 'none', fontWeight: 600, letterSpacing: 0 },
      },
    },
    MuiTab: {
      styleOverrides: {
        root: { textTransform: 'none', minHeight: 38, fontSize: 11, padding: '0 16px' },
      },
    },
    MuiTabs: {
      styleOverrides: {
        indicator: { backgroundColor: '#F59E0B' },
      },
    },
    MuiTextField: {
      defaultProps: { size: 'small', variant: 'outlined' },
    },
    MuiOutlinedInput: {
      styleOverrides: {
        root: {
          background: '#0D1117',
          fontSize: 12,
          '& .MuiOutlinedInput-notchedOutline': { borderColor: '#30363D' },
          '&:hover .MuiOutlinedInput-notchedOutline': { borderColor: '#484F58' },
          '&.Mui-focused .MuiOutlinedInput-notchedOutline': { borderColor: '#F59E0B' },
        },
        input: { padding: '7px 10px' },
      },
    },
    MuiSelect: {
      defaultProps: { size: 'small' },
      styleOverrides: {
        select: { fontSize: 12 },
      },
    },
    MuiInputLabel: {
      styleOverrides: {
        root: {
          fontSize: 11,
          '&.Mui-focused': { color: '#F59E0B' },
        },
      },
    },
    MuiSlider: {
      styleOverrides: {
        root: { color: '#F59E0B', height: 3 },
        thumb: { width: 12, height: 12 },
        rail: { background: '#30363D' },
      },
    },
    MuiChip: {
      styleOverrides: {
        root: { borderRadius: 2, height: 24, fontSize: 11 },
      },
    },
    MuiPaper: {
      styleOverrides: {
        root: { backgroundImage: 'none' },
      },
    },
    MuiDivider: {
      styleOverrides: {
        root: { borderColor: '#21262D' },
      },
    },
    MuiLinearProgress: {
      styleOverrides: {
        root: { height: 3, borderRadius: 0, backgroundColor: '#21262D' },
      },
    },
    MuiAlert: {
      styleOverrides: {
        root: { borderRadius: 2, fontSize: 12 },
      },
    },
    MuiStepIcon: {
      styleOverrides: {
        root: {
          color: '#21262D',
          '&.Mui-active': { color: '#F59E0B' },
          '&.Mui-completed': { color: '#10B981' },
        },
      },
    },
    MuiStepLabel: {
      styleOverrides: {
        label: {
          fontSize: 10,
          fontFamily: "ui-monospace, 'SF Mono', monospace",
          textTransform: 'uppercase',
          letterSpacing: '0.06em',
          '&.Mui-active': { color: '#F59E0B' },
          '&.Mui-completed': { color: '#8B949E' },
        },
      },
    },
    MuiFormControlLabel: {
      styleOverrides: {
        label: { fontSize: 12 },
      },
    },
    MuiCheckbox: {
      styleOverrides: {
        root: { color: '#30363D', padding: 4 },
      },
    },
    MuiTooltip: {
      styleOverrides: {
        tooltip: { fontSize: 11 },
      },
    },
    MuiAutocomplete: {
      styleOverrides: {
        paper: { background: '#1C2129', border: '1px solid #30363D' },
        option: { fontSize: 12 },
        tag: { height: 22, fontSize: 11 },
      },
    },
  },
})
