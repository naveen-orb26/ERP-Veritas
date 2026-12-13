import Link
from "next/link"

import {

  getRawMaterial,

} from "@/lib/api/raw-materials-server"


export default async function
RawMaterialDetailPage({

  params,
}: {
  params: Promise<{
    id: string
  }>
}) {

  const { id } =
    await params

  const rawMaterial =
    await getRawMaterial(id)

  return (

    <div
      className="
        p-6
        space-y-6
      "
    >

      <Link

        href="/raw-materials"

        className="
          inline-flex
          items-center
          gap-2
          rounded-xl
          border
          border-zinc-200
          px-4
          py-2
          text-sm
          transition
          hover:bg-zinc-100
          dark:border-zinc-800
          dark:hover:bg-zinc-900
        "
      >
        ← Back to Raw Materials
      </Link>

      <div
        className="
          flex
          flex-col
          gap-4
          md:flex-row
          md:items-center
          md:justify-between
        "
      >

        <div>

          <div
            className="
              flex
              items-center
              gap-3
            "
          >

            <h1
              className="
                text-3xl
                font-bold
              "
            >
              {
                rawMaterial.material_name
              }
            </h1>

            <div
              className={`
                inline-flex
                items-center
                rounded-full
                px-3
                py-1
                text-xs
                font-semibold
                border

                ${
                  rawMaterial.is_active
                    ? `
                      border-green-200
                      bg-green-50
                      text-green-700
                      dark:border-green-900
                      dark:bg-green-950/40
                      dark:text-green-300
                    `
                    : `
                      border-red-200
                      bg-red-50
                      text-red-700
                      dark:border-red-900
                      dark:bg-red-950/40
                      dark:text-red-300
                    `
                }
              `}
            >
              {
                rawMaterial.is_active
                  ? "Active"
                  : "Inactive"
              }
            </div>

          </div>

          <p
            className="
              mt-2
              text-sm
              text-zinc-500
            "
          >
            {
              rawMaterial.material_code
            }
          </p>

        </div>

        <Link

          href={
            `/raw-materials/${id}/edit`
          }

          className="
            inline-flex
            items-center
            rounded-xl
            bg-zinc-900
            px-4
            py-2
            text-sm
            font-medium
            text-white
            transition
            hover:opacity-90
            dark:bg-white
            dark:text-black
          "
        >
          Edit Raw Material
        </Link>

      </div>


      <div
        className="
          grid
          grid-cols-1
          gap-6
          md:grid-cols-2
        "
      >

        <div
          className="
            rounded-2xl
            border
            border-zinc-200
            bg-white
            p-6
            dark:border-zinc-800
            dark:bg-zinc-950
          "
        >

          <h2
            className="
              mb-4
              text-lg
              font-semibold
            "
          >
            Material Information
          </h2>

          <div
            className="
              space-y-4
            "
          >

            <div>

              <p
                className="
                  text-xs
                  uppercase
                  tracking-wide
                  text-zinc-500
                "
              >
                Chemical Identity
              </p>

              <p
                className="
                  mt-1
                  text-sm
                  font-medium
                "
              >
                {
                  rawMaterial
                  .chemical_identity
                }
              </p>

            </div>

            <div>

              <p
                className="
                  text-xs
                  uppercase
                  tracking-wide
                  text-zinc-500
                "
              >
                Category
              </p>

              <p
                className="
                  mt-1
                  text-sm
                  font-medium
                "
              >
                {
                  rawMaterial
                  .material_category
                }
              </p>

            </div>

            <div>

              <p
                className="
                  text-xs
                  uppercase
                  tracking-wide
                  text-zinc-500
                "
              >
                Base Unit
              </p>

              <p
                className="
                  mt-1
                  text-sm
                  font-medium
                "
              >
                {
                  rawMaterial
                  .base_unit
                }
              </p>

            </div>

          </div>

        </div>


        <div
          className="
            rounded-2xl
            border
            border-zinc-200
            bg-white
            p-6
            dark:border-zinc-800
            dark:bg-zinc-950
          "
        >

          <h2
            className="
              mb-4
              text-lg
              font-semibold
            "
          >
            Inventory Controls
          </h2>

          <div
            className="
              space-y-4
            "
          >

            <div>

              <p
                className="
                  text-xs
                  uppercase
                  tracking-wide
                  text-zinc-500
                "
              >
                Minimum Stock
              </p>

              <p
                className="
                  mt-1
                  text-sm
                  font-medium
                "
              >
                {
                  rawMaterial
                  .minimum_quantity
                }
              </p>

            </div>

            <div>

              <p
                className="
                  text-xs
                  uppercase
                  tracking-wide
                  text-zinc-500
                "
              >
                MOQ (Order Quantity)
              </p>

              <p
                className="
                  mt-1
                  text-sm
                  font-medium
                "
              >
                {
                  rawMaterial
                  .reorder_quantity
                }
              </p>

            </div>

          </div>

        </div>

      </div>


      <div
        className="
          rounded-2xl
          border
          border-zinc-200
          bg-white
          p-6
          dark:border-zinc-800
          dark:bg-zinc-950
        "
      >

        <h2
          className="
            mb-4
            text-lg
            font-semibold
          "
        >
          Description
        </h2>

        <p
          className="
            text-sm
            leading-6
            text-zinc-600
            dark:text-zinc-300
          "
        >
          {
            rawMaterial.description
            || "No description provided."
          }
        </p>

      </div>

    </div>
  )
}