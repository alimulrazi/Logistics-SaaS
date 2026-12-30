import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "./api";
import { Documents } from "./Documents";
import type { Allocation, Customer, Driver, Job, JobStatus, Session, Summary, Vehicle } from "./types";

interface Data {
  summary: Summary; jobs: Job[]; drivers: Driver[]; vehicles: Vehicle[];
  customers: Customer[]; allocations: Allocation[];
}

const NEXT: Partial<Record<JobStatus, JobStatus>> = { ASSIGNED: "IN_TRANSIT", IN_TRANSIT: "COMPLETED" };
const label = (s: string) => s.replace("_", " ").toLowerCase();

export function Dashboard({ session, onLogout }: { session: Session; onLogout: () => void }) {
  const canWrite = session.role !== "VIEWER";
  const [data, setData] = useState<Data | null>(null);
  const [filter, setFilter] = useState<JobStatus | "">("");
  const [error, setError] = useState("");

  const fail = useCallback((err: unknown) => setError((err as Error).message), []);

  const load = useCallback(async () => {
    try {
      const [summary, page, drivers, vehicles, customers, allocations] = await Promise.all([
        api<Summary>("/dashboard/summary"),
        api<{ items: Job[] }>(`/jobs${filter ? `?status=${filter}` : ""}`),
        api<Driver[]>("/drivers"),
        api<Vehicle[]>("/vehicles"),
        api<Customer[]>("/customers"),
        api<Allocation[]>("/allocations"),
      ]);
      setData({ summary, jobs: page.items, drivers, vehicles, customers, allocations });
    } catch (err) { fail(err); }
  }, [filter, fail]);

  useEffect(() => { void load(); }, [load]);

  const act = async (path: string, method: string, body: unknown) => {
    setError("");
    try { await api(path, { method, body }); await load(); return true; }
    catch (err) { fail(err); return false; }
  };

  async function createJob(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const values = Object.fromEntries(new FormData(form));
    if (await act("/jobs", "POST", { ...values, weight_kg: Number(values.weight_kg) })) form.reset();
  }

  function assign(e: FormEvent<HTMLFormElement>, jobId: string) {
    e.preventDefault();
    void act(`/jobs/${jobId}/assign`, "POST", Object.fromEntries(new FormData(e.currentTarget)));
  }

  if (!data) return <main><p>{error || "Loading…"}</p></main>;
  const { summary } = data;
  const available = data.drivers.filter((d) => d.status === "AVAILABLE");

  return (
    <main>
      <header>
        <h1>{session.tenant_name}</h1>
        <button className="secondary" onClick={onLogout}>Sign out</button>
      </header>
      {error && <p role="alert" className="error card">{error}</p>}

      <section className="stats">
        {([["Total jobs", summary.total_jobs], ["Pending jobs", summary.pending_jobs],
           ["Completed jobs", summary.completed_jobs], ["Available drivers", summary.drivers_by_status.AVAILABLE]] as const)
          .map(([name, value]) => <div className="card" key={name}><span>{name}</span><strong>{value}</strong></div>)}
      </section>

      <section className="card">
        <h2>Driver availability</h2>
        <ul className="drivers">
          {data.drivers.map((d) => <li key={d.id}>{d.full_name} <span className={`badge ${d.status}`}>{label(d.status)}</span></li>)}
        </ul>
      </section>

      <section className="card">
        <h2>Job allocations</h2>
        <div className="scroll">
          <table>
            <thead><tr><th>Job</th><th>Customer</th><th>Driver</th><th>Vehicle</th><th>Job status</th><th>Allocation</th></tr></thead>
            <tbody>
              {data.allocations.map((a) => (
                <tr key={a.id}>
                  <td>{a.job_reference}</td><td>{a.customer_name}</td><td>{a.driver_name}</td><td>{a.vehicle_registration}</td>
                  <td><span className={`badge ${a.job_status}`}>{label(a.job_status)}</span></td><td>{label(a.status)}</td>
                </tr>
              ))}
              {!data.allocations.length && <tr><td colSpan={6}>No allocations yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card">
        <h2>Jobs</h2>
        <label className="inline">Status
          <select value={filter} onChange={(e) => setFilter(e.target.value as JobStatus | "")}>
            <option value="">All</option>
            {["PENDING", "ASSIGNED", "IN_TRANSIT", "COMPLETED", "CANCELLED"].map((s) => <option key={s} value={s}>{label(s)}</option>)}
          </select>
        </label>
        <div className="scroll">
          <table>
            <thead><tr><th>Reference</th><th>Deliver to</th><th>kg</th><th>Status</th><th>Action</th></tr></thead>
            <tbody>
              {data.jobs.map((job) => {
                const next = NEXT[job.status];
                return (
                  <tr key={job.id}>
                    <td>{job.reference}</td><td>{job.delivery_address}</td><td>{job.weight_kg}</td>
                    <td><span className={`badge ${job.status}`}>{label(job.status)}</span></td>
                    <td>
                      {canWrite && job.status === "PENDING" && (
                        <form className="row" onSubmit={(e) => assign(e, job.id)}>
                          <select name="driver_id" required aria-label={`Driver for ${job.reference}`}>
                            <option value="">Driver…</option>
                            {available.map((d) => <option key={d.id} value={d.id}>{d.full_name}</option>)}
                          </select>
                          <select name="vehicle_id" required aria-label={`Vehicle for ${job.reference}`}>
                            <option value="">Vehicle…</option>
                            {data.vehicles.map((v) => <option key={v.id} value={v.id}>{v.registration} ({v.capacity_kg} kg)</option>)}
                          </select>
                          <button>Assign</button>
                        </form>
                      )}
                      {canWrite && next && (
                        <button onClick={() => void act(`/jobs/${job.id}/status`, "PATCH", { status: next })}>Mark {label(next)}</button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {canWrite && (
        <section className="card">
          <h2>New job</h2>
          <form className="grid" onSubmit={createJob}>
            <label>Customer<select name="customer_id" required>{data.customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
            <label>Reference<input name="reference" required pattern="[A-Za-z0-9\-]{3,30}" /></label>
            <label>Pickup address<input name="pickup_address" required /></label>
            <label>Delivery address<input name="delivery_address" required /></label>
            <label>Weight (kg)<input name="weight_kg" type="number" min="1" max="44000" required /></label>
            <label>Date<input name="scheduled_date" type="date" required /></label>
            <button>Create job</button>
          </form>
        </section>
      )}

      <Documents canWrite={canWrite} onChanged={load} onError={fail} />
    </main>
  );
}
