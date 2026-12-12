import {
  getSalesOrderOverview,
} from "@/lib/api/sales-server"

import DetailView
from "@/components/sales/detail-view"

import { requireAuth } from "@/lib/auth/require-auth"

interface Props {

  params: Promise<{

    id: string

  }>

}

export default async function
SalesOrderPage({

  params,

}: Props) {

  const { id } =
    await params

  const user =
    await requireAuth()

  const order =
    await getSalesOrderOverview(
      id
    )

  return (

    <DetailView
      order={order}
      role={user.role}
    />

  )

}