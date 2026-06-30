import { configureStore } from '@reduxjs/toolkit'
import healthReducer from './healthSlice'
import rankReducer   from './rankSlice'
import uiReducer     from './uiSlice'

export const store = configureStore({
  reducer: {
    health: healthReducer,
    rank:   rankReducer,
    ui:     uiReducer,
  },
})
