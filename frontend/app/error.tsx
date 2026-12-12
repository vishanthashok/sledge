"use client";
export default function ErrorPage({reset}:{reset:()=>void}){
  return <main className="panel failure"><h2>Unable to display this case</h2><button onClick={reset}>Retry</button> <a href="/">Return to demo houses</a></main>
}
