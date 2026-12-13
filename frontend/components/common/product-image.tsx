type Props = {

  src?: string | null

  alt: string

  srNumber?: string

}

export default function ProductImage({

  src,

  alt,

  srNumber,

}: Props) {

  return (

    <div
      className="
        flex
        justify-center
      "
    >

      {src ? (

        <img /* eslint-disable-line @next/next/no-img-element -- uploaded media or a blob: preview; next/image cannot optimise these */
          src={src}
          alt={alt}
          className="
            h-[170px]
            w-[170px]
            rounded-lg
            border
            border-zinc-800
            object-cover
            bg-zinc-950
          "
        />

      ) : (

        <div
          className="
            flex
            h-[170px]
            w-[170px]
            flex-col
            items-center
            justify-center
            rounded-lg
            border
            border-dashed
            border-zinc-700
            bg-zinc-950
            px-4
            text-center
          "
        >

          <div
            className="
              text-5xl
            "
          >
            📦
          </div>

          <p
            className="
              mt-3
              text-sm
              font-medium
              text-zinc-300
            "
          >
            No Product Image
          </p>

          <p
            className="
              mt-1
              text-xs
              text-zinc-500
            "
          >
            Upload from Product Master
          </p>

          {srNumber && (

            <p
              className="
                mt-3
                text-[11px]
                text-zinc-600
                break-all
              "
            >
              {srNumber}
            </p>

          )}

        </div>

      )}

    </div>

  )

}