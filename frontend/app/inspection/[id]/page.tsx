import InspectionDetail
  from "@/components/inspection/inspection-detail" 

import {
  getInspection,
} from "@/lib/api/inspection-server"

interface Props {

  params: Promise<{
    id: string
  }>

}

export default async function
InspectionPage({

  params,

}: Props) {

  const { id } = await params

  const inspection =
    await getInspection(id)

  return (

    <InspectionDetail

      inspection={inspection}

    />

  )

}