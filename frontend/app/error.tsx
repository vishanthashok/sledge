"use client";
import Link from "next/link";
export default function ErrorPage({reset}:{reset:()=>void}){
  return <main className="panel failure"><h2>Unable to display this case</h2><button onClick={reset}>Retry</button> <Link href="/">Return to demo houses</Link></main>
}
