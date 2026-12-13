import { unstable_rethrow } from "next/navigation"
import JobCardForm
from "@/components/production/job-card-form"

import {
  getProductionRequest,
} from "@/lib/api/job-cards-server"

interface Props{

  searchParams:Promise<{

    productionRequest?:string

  }>

}

export default async function
CreateJobCardPage({

  searchParams,

}:Props){

  const {
    productionRequest,
  } = await searchParams

  if (!productionRequest) {
    return (
      <div className="mx-auto max-w-2xl p-8 text-center text-white">
        <h1 className="mb-4 text-3xl font-bold">Create Job Card</h1>
        <p className="mb-6 text-zinc-400">
          A Production Request is required to generate a Job Card. Please select a pending production request from the list.
        </p>
        <a
          href="/production/requests"
          className="inline-flex items-center rounded-lg bg-lime-400 px-5 py-2.5 font-semibold text-black transition-colors hover:bg-lime-300"
        >
          View Production Requests →
        </a>
      </div>
    )
  }

  let request
  try {
    request = await getProductionRequest(productionRequest)
  } catch (err: any) {
    unstable_rethrow(err)
    return (
      <div className="mx-auto max-w-2xl p-8 text-center text-white">
        <h1 className="mb-4 text-3xl font-bold text-red-400">Production Request Not Found</h1>
        <p className="mb-6 text-zinc-400">
          The requested Production Request ID #{productionRequest} could not be retrieved.
        </p>
        <a
          href="/production/requests"
          className="inline-flex items-center rounded-lg bg-zinc-800 px-5 py-2.5 font-medium text-white hover:bg-zinc-700"
        >
          Back to Production Requests
        </a>
      </div>
    )
  }

  return(

    <div
      className="p-8 text-white"
    >

      <h1
        className="mb-8 text-3xl font-bold"
      >

        Create Job Card

      </h1>

      <JobCardForm
        request={request}
      />

    </div>

  )

}