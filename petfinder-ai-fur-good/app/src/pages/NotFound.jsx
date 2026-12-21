import { Link } from 'react-router-dom'
export default function NotFound() {
  return (
    <div className="card pad" style={{ maxWidth: 520 }}>
      <h1>Page not found</h1>
      <p className="muted">That appeal or page does not exist in this demo.</p>
      <Link className="btn btn-primary" to="/">Back to appeals</Link>
    </div>
  )
}
