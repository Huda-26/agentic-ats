'use client'

import { create } from 'zustand'
import { AuthUser, getMeApi, loginApi } from './api'

interface AuthState {
  user: AuthUser | null
  token: string | null
  loading: boolean
  hydrated: boolean
  login: (username: string, password: string) => Promise<void>
  logout: () => void
  hydrate: () => Promise<void>
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  token: null,
  loading: false,
  hydrated: false,

  login: async (username: string, password: string) => {
    set({ loading: true })
    try {
      const res = await loginApi(username, password)
      localStorage.setItem('ats_token', res.access_token)
      localStorage.setItem('ats_user', JSON.stringify(res.user))
      set({ token: res.access_token, user: res.user, loading: false, hydrated: true })
    } catch (err) {
      set({ loading: false })
      throw err
    }
  },

  logout: () => {
    if (typeof window !== 'undefined') {
      localStorage.removeItem('ats_token')
      localStorage.removeItem('ats_user')
    }
    set({ user: null, token: null })
  },

  hydrate: async () => {
    if (typeof window === 'undefined') return
    const tok = localStorage.getItem('ats_token')
    if (!tok) {
      set({ hydrated: true, user: null, token: null })
      return
    }
    try {
      const me = await getMeApi()
      set({ user: me, token: tok, hydrated: true })
    } catch {
      localStorage.removeItem('ats_token')
      localStorage.removeItem('ats_user')
      set({ user: null, token: null, hydrated: true })
    }
  },
}))
