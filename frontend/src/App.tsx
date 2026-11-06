import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider } from 'react-router-dom'
import { router } from './routes'
import { AccesoGate } from './features/acceso/AccesoGate'

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } })

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AccesoGate>
        <RouterProvider router={router} />
      </AccesoGate>
    </QueryClientProvider>
  )
}
