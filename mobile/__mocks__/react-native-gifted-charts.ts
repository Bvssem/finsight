/**
 * Automatic Jest mock for react-native-gifted-charts (root __mocks__ dir, see
 * jest.config.js). The library renders through react-native-svg, which has no
 * place in unit tests: each chart is replaced by a plain View carrying a
 * stable testID ("chart-pie", "chart-bar", …) plus its `data` prop serialized
 * as JSON text, so screens can be asserted without the SVG internals.
 */
import React from "react";
import { Text, View } from "react-native";

interface MockChartProps {
  data?: unknown;
  /** Stacked bars pass their series through stackData instead of data. */
  stackData?: unknown;
}

const makeChartStub = (kind: string) =>
  function MockChart(props: MockChartProps) {
    return React.createElement(
      View,
      { testID: `chart-${kind}` },
      React.createElement(Text, null, JSON.stringify(props.data ?? props.stackData ?? null)),
    );
  };

export const PieChart = makeChartStub("pie");
export const BarChart = makeChartStub("bar");
export const LineChart = makeChartStub("line");
