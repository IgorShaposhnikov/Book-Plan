import { Fragment } from 'react'

export interface LinesProps {
  lines: string[]
}

export default function Lines({ lines }: LinesProps) {
  return lines.map((line, index) => (
    <Fragment key={line}>
      {index > 0 && <br />}
      {line}
    </Fragment>
  ))
}
