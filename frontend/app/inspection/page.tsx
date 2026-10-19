import Link from "next/link";
import StatusBadge from "@/components/common/status-badge";

import {
    getInspections,
} from "@/lib/api/inspection-server";

export default async function InspectionPage() {

    const inspections = await getInspections();
    console.log(inspections);

    return (

        <div className="p-8 text-white">

            <div
                className="
                    mb-8
                    flex
                    items-center
                    justify-between
                "
            >

                <div>

                    <h1
                        className="
                            text-3xl
                            font-bold
                        "
                    >
                        Inspection
                    </h1>

                    <p
                        className="
                            mt-2
                            text-sm
                            text-zinc-400
                        "
                    >
                        Monitor production batches awaiting quality inspection.
                    </p>

                </div>

            </div>

            <div
                className="
                    overflow-hidden
                    rounded-xl
                    border
                    border-zinc-800
                "
            >

                <table className="w-full">

                    <thead
                        className="
                            bg-zinc-900
                        "
                    >

                        <tr>

                            <th className="p-4 text-left">
                                Batch
                            </th>

                            <th className="p-4 text-left">
                                Job Card
                            </th>

                            <th className="p-4 text-left">
                                Sales Order
                            </th>

                            <th className="p-4 text-left">
                                Customer
                            </th>

                            <th className="p-4 text-left">
                                Accepted
                            </th>

                            <th className="p-4 text-left">
                                Rejected
                            </th>

                            <th className="p-4 text-left">
                                Yet to Inspect
                            </th>

                            <th className="p-4 text-left">
                                Status
                            </th>

                        </tr>

                    </thead>

                    <tbody>

                        {
                            inspections.length === 0

                                ? (

                                    <tr>

                                        <td
                                            colSpan={8}
                                            className="
                                                p-8
                                                text-center
                                                text-zinc-500
                                            "
                                        >
                                            No batches are awaiting inspection.
                                        </td>

                                    </tr>

                                )

                                : (

                                    inspections.map((inspection: any) => (

                                        <tr
                                            key={inspection.id}
                                            className="
                                                border-t
                                                border-zinc-800
                                            "
                                        >

                                            <td className="p-4">

                                                <Link
                                                  href={`/production/batches/${inspection.batch_id}#inspection`}
                                                  className="
                                                      font-medium
                                                      text-blue-400
                                                      hover:underline
                                                  "
                                              >
                                                  {inspection.batch_number}
                                              </Link>

                                            </td>

                                            <td className="p-4">
                                                {inspection.job_card_number}
                                            </td>

                                            <td className="p-4">
                                                {inspection.order_number ?? "-"}
                                            </td>

                                            <td className="p-4">
                                                {inspection.customer_name ?? "-"}
                                            </td>

                                            <td className="p-4">
                                                {inspection.accepted_quantity}
                                            </td>

                                            <td className="p-4">
                                                {inspection.rejected_quantity}
                                            </td>

                                            <td className="p-4">
                                                {inspection.yet_to_inspect}
                                            </td>

                                            <td className="p-4">

                                                <StatusBadge
                                                    status={inspection.status}
                                                />

                                            </td>

                                        </tr>

                                    ))

                                )

                        }

                        </tbody>

                </table>

            </div>

        </div>

    );

}