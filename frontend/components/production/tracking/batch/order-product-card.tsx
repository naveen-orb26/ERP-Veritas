import type { BatchDetail, DisplayValue, OrderHeaderFields, ProductFields } from "@/lib/api/production-types"
import ProductImage from "@/components/common/product-image"

type OrderProductSource = OrderHeaderFields &
  ProductFields & { header?: OrderHeaderFields; product?: ProductFields }

type Props = {
  batch?: BatchDetail
  data?: OrderProductSource
}

function Row({
  label,
  value,
}: {
  label: string
  value: DisplayValue
}) {
  return (
    <div
      className="
        flex
        items-center
        justify-between
        border-b
        border-zinc-800
        py-3
      "
    >
      <span
        className="
          text-sm
          text-zinc-400
        "
      >
        {label}
      </span>

      <span
        className="
          text-right
          font-medium
        "
      >
        {value ?? "-"}
      </span>
    </div>
  )
}

export default function OrderProductCard({
  batch,
  data,
}: Props) {

  // Supports both Batch Detail and Job Card Detail

  // A batch is flat; a job card nests header and product.
  const source: OrderProductSource = batch ?? data ?? {}

  const header: OrderHeaderFields = source.header ?? source

  const product: ProductFields = source.product ?? source

  return (
    <div
      className="
        rounded-xl
        border
        border-zinc-800
        bg-zinc-900
        p-6
      "
    >
      <h2
        className="
          mb-6
          text-xl
          font-semibold
        "
      >
        Order & Product
      </h2>

      <div
        className="
          mb-6
          flex
          justify-center
        "
      >

        <ProductImage

          src={product.image}

          alt={product.product_name ?? "Product"}

          srNumber={product.sr_number ?? undefined}

        />

      </div>

      <Row
        label="Sales Order"
        value={header.sales_order_number}
      />

      <Row
        label="Customer"
        value={header.customer_name}
      />

      <Row
        label="Production Request"
        value={header.production_request_number}
      />

      <Row
        label="Job Card"
        value={header.job_card_number}
      />

      <div
        className="
          my-6
          border-t
          border-zinc-800
        "
      />

      <Row
        label="SR Number"
        value={product.sr_number}
      />

      <Row
        label="Product"
        value={product.product_name}
      />

      <Row
        label="Category"
        value={product.category}
      />

      <Row
        label="Variant"
        value={product.variant}
      />

      <Row
        label="Colour"
        value={product.color ?? product.colour}
      />

      <Row
        label="Base Unit"
        value={product.base_unit}
      />

      <Row
        label="Units / Base Unit"
        value={product.units_per_base_unit}
      />
    </div>
  )
}