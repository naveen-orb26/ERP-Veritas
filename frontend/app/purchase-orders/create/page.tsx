import PurchaseOrderForm
from "@/components/purchase-orders/purchase-order-form"

import {

  getVendors,

} from "@/lib/api/vendors"

import {

  getMaterialSourcesServer,

} from "@/lib/api/material-sources-server"

import {

  getWarehousesServer,

} from "@/lib/api/warehouses-server"

import { getCompanyProfile } from "@/lib/api/company-server"


export default async function
CreatePurchaseOrderPage() {

  const [

    vendors,

    materialSources,

    warehouses,

    company,

  ] = await Promise.all([

    getVendors(),

    getMaterialSourcesServer(),

    getWarehousesServer(),

    getCompanyProfile(),
  ])

  return (

    <div
      className="
        p-6
      "
    >

      <PurchaseOrderForm

        vendors={vendors}

        materialSources={
          materialSources
        }

        company={company}

        warehouses={
          warehouses
        }

      />

    </div>
  )
}