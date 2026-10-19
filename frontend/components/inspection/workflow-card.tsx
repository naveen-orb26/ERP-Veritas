type Props = {

  workflow: any

}

export default function WorkflowCard({

  workflow,

}: Props) {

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
          text-xl
          font-semibold
        "
      >
        Workflow
      </h2>

      <div
        className="
          mt-6
          space-y-5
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
            Current Status
          </p>

          <p
            className="
              mt-2
              text-lg
              font-semibold
            "
          >
            {workflow.status_display}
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
            Next Stage
          </p>

          <p
            className="
              mt-2
              text-lg
              font-semibold
            "
          >
            Packing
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
            Remaining To Pack
          </p>

          <p
            className="
              mt-2
              text-lg
              font-semibold
              text-yellow-400
            "
          >
            {workflow.remaining_to_pack}
          </p>

        </div>

      </div>

    </div>

  )

}